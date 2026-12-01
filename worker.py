"""
The background thread: listens for "Nova", runs commands, speaks replies and fires reminders.
Everything that touches your PC (volume, apps, reminders...) runs here, one thing at a time,
so the windows never freeze and nothing runs twice at once.
"""
import queue
import re
import sys
import time

from PySide6.QtCore import QThread, Signal

import files
import reminders
import settings
import skills

WHISPER_MODEL = "base.en"  # only used when running from source with "stt": "whisper"
PROMPT = "Nova, open Spotify. Nova, play a song on BitChord. Set the volume to 40."


class Worker(QThread):
    status = Signal(str)       # loading / listening / thinking / speaking / paused
    log = Signal(str, str)     # who ("You" or "NOVA"), text: the conversation
    result = Signal(str, str)  # tag, reply: answers to dashboard buttons
    quit_app = Signal()

    def __init__(self):
        super().__init__()
        self.q = queue.Queue()
        self.alive = True
        self.paused = False
        self.speak_enabled = settings.ui()["speak"]
        self.engine = None

    # ---- called from the windows (any thread)
    def submit(self, text, speak=True, tag=None, show=True):
        """Queue a command. show=False keeps it out of the conversation; tag routes the reply to a button."""
        self.q.put((text, speak, tag, show))

    # ---- inside the worker thread
    def _tts(self, text):
        if self.engine and self.speak_enabled:
            self.status.emit("speaking")
            self.engine.say(text)
            self.engine.runAndWait()

    def say(self, text):
        self.log.emit("NOVA", text)
        self._tts(text)

    def process(self, command, speak=True, tag=None, show=True):
        self.status.emit("thinking")
        if show:
            self.log.emit("You", command)
        try:
            reply, keep = skills.handle(command)
        except Exception as e:
            reply, keep = f"Sorry, that failed: {e}", True
        if tag:
            self.result.emit(tag, reply)
        if reply:
            if show:
                self.log.emit("NOVA", reply)
            if speak:
                self._tts(reply)
        if not keep:
            self.alive = False
            self.quit_app.emit()

    def drain(self):
        while self.alive and not self.q.empty():
            self.process(*self.q.get_nowait())

    def alerts(self):
        for msg in reminders.check():
            self.say(msg)

    def greet(self):
        summary = reminders.summary()
        if summary:
            self.say(summary)

    def run(self):
        import comtypes

        comtypes.CoInitialize()  # needed for volume control and text-to-speech
        import pyttsx3

        self.engine = pyttsx3.init()
        self.status.emit("loading")
        cfg = settings.load()
        files.warm()  # build the file index in the background
        use_whisper = cfg.get("stt", "google") == "whisper"  # optional offline mode
        if use_whisper and getattr(sys, "frozen", False):
            self.log.emit("NOVA", "Offline Whisper isn't included in the downloadable app, so I'll use the online speech service.")
            use_whisper = False
        try:
            import speech_recognition as sr

            if use_whisper:
                self.log.emit("NOVA", "Loading the local Whisper model (first run downloads ~150 MB)...")
                import numpy as np
                from faster_whisper import WhisperModel

                model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")
            recognizer = sr.Recognizer()
            recognizer.dynamic_energy_threshold = True
            mic = sr.Microphone(sample_rate=16000)
            source = mic.__enter__()
        except Exception as e:
            self.log.emit("NOVA", f"Voice is unavailable ({e}). You can still type commands.")
            self.greet()
            while self.alive:
                self.status.emit("listening")
                try:
                    self.q.put(self.q.get(timeout=0.5))  # wait for a typed command
                except queue.Empty:
                    pass
                self.drain()
                self.alerts()
            return

        def transcribe(audio):
            if use_whisper:
                raw = audio.get_raw_data(convert_rate=16000, convert_width=2)
                pcm = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
                segments, _ = model.transcribe(pcm, language="en", beam_size=1, vad_filter=True, initial_prompt=PROMPT)
                return " ".join(s.text for s in segments).strip().lower()
            try:  # default: free cloud speech service, nothing to download
                return recognizer.recognize_google(audio, language=cfg.get("language", "en-US")).lower()
            except sr.UnknownValueError:
                return ""
            except sr.RequestError:
                self.log.emit("NOVA", "The speech service is unreachable. Check your internet connection.")
                return ""

        try:
            recognizer.adjust_for_ambient_noise(source, duration=1)
            self.say("Nova is ready.")
            self.greet()
            while self.alive:
                self.drain()
                self.alerts()
                if not self.alive:
                    break
                if self.paused:
                    self.status.emit("paused")
                    time.sleep(0.3)
                    continue
                self.status.emit("listening")
                try:
                    audio = recognizer.listen(source, timeout=1, phrase_time_limit=10)
                except sr.WaitTimeoutError:
                    continue
                self.status.emit("thinking")
                heard = transcribe(audio)
                m = re.search(r"\bnova\b", heard)
                if not m:
                    continue
                command = heard[m.end():].strip(" ,.!?")
                if not command:
                    self.say("Yes?")
                    self.status.emit("listening")
                    try:
                        command = transcribe(recognizer.listen(source, timeout=5, phrase_time_limit=10))
                    except sr.WaitTimeoutError:
                        continue
                if command:
                    self.process(command)
        finally:
            mic.__exit__(None, None, None)
