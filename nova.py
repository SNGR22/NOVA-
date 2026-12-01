"""
NOVA v0.2 - voice assistant for Windows.
Cloud speech recognition (offline Whisper optional) + a small desktop window.

Say "Nova, play Blinding Lights on Spotify" or type a command in the box.
Run:  python nova.py
"""
import math
import queue
import re
import sys

from PySide6.QtCore import QPointF, QThread, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextEdit,
                               QVBoxLayout, QWidget)

import files
import reminders
import settings
import skills

WHISPER_MODEL = "base.en"  # try "tiny.en" for speed, "small.en" for accuracy
PROMPT = "Nova, open Spotify. Nova, play a song on BitChord. Set the volume to 40."


class Worker(QThread):
    status = Signal(str)  # loading / listening / thinking / speaking
    log = Signal(str, str)  # who, text
    quit_app = Signal()

    def __init__(self):
        super().__init__()
        self.q = queue.Queue()
        self.alive = True

    def submit(self, text):
        self.q.put(text)

    def speak(self, text):
        self.log.emit("NOVA", text)
        self.status.emit("speaking")
        self.engine.say(text)
        self.engine.runAndWait()

    def process(self, command):
        self.status.emit("thinking")
        try:
            reply, keep = skills.handle(command)
        except Exception as e:
            reply, keep = f"Sorry, that failed: {e}", True
        if reply:
            self.speak(reply)
        if not keep:
            self.alive = False
            self.quit_app.emit()

    def drain(self):
        while self.alive and not self.q.empty():
            cmd = self.q.get_nowait()
            self.log.emit("You", cmd)
            self.process(cmd)

    def alerts(self):
        for msg in reminders.check():
            self.speak(msg)

    def greet(self):
        summary = reminders.summary()
        if summary:
            self.speak(summary)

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
                segments, _ = model.transcribe(
                    pcm, language="en", beam_size=1, vad_filter=True, initial_prompt=PROMPT
                )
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
            self.speak("Nova is ready.")
            self.greet()
            while self.alive:
                self.drain()
                self.alerts()
                if not self.alive:
                    break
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
                    self.speak("Yes?")
                    self.status.emit("listening")
                    try:
                        command = transcribe(recognizer.listen(source, timeout=5, phrase_time_limit=10))
                    except sr.WaitTimeoutError:
                        continue
                if command:
                    self.log.emit("You", command)
                    self.process(command)
        finally:
            mic.__exit__(None, None, None)


class Orb(QWidget):
    COLORS = {"loading": "#8a8f98", "listening": "#3b82f6", "thinking": "#f59e0b", "speaking": "#10b981"}

    def __init__(self):
        super().__init__()
        self.setFixedSize(120, 120)
        self.state, self.t = "loading", 0.0
        self.timer = QTimer(self, interval=40)
        self.timer.timeout.connect(self.tick)
        self.timer.start()

    def tick(self):
        self.t += 0.12
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        color = QColor(self.COLORS.get(self.state, "#8a8f98"))
        glow = QColor(color)
        glow.setAlpha(60)
        pulse = 0 if self.state == "loading" else 6 * math.sin(self.t)
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(60, 60), 50 + pulse, 50 + pulse)
        p.setBrush(color)
        p.drawEllipse(QPointF(60, 60), 34, 34)


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("NOVA")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        self.resize(360, 460)
        self.setStyleSheet(
            "QWidget{background:#14161a;color:#e6e8eb;font-size:13px}"
            "QTextEdit,QLineEdit{background:#1c1f26;border:1px solid #2a2f3a;border-radius:8px;padding:6px}"
            "QPushButton{background:#2a2f3a;border:none;border-radius:8px;padding:7px 14px}"
        )
        self.orb = Orb()
        self.label = QLabel("Starting...")
        self.label.setAlignment(Qt.AlignCenter)
        self.view = QTextEdit(readOnly=True)
        self.input = QLineEdit(placeholderText="Type a command and press Enter")
        self.input.returnPressed.connect(self.send)

        layout = QVBoxLayout(self)
        layout.addWidget(self.orb, alignment=Qt.AlignCenter)
        layout.addWidget(self.label)
        layout.addWidget(self.view)
        row = QHBoxLayout()
        row.addWidget(self.input)
        button = QPushButton("Settings")
        button.clicked.connect(settings.open_config)
        row.addWidget(button)
        layout.addLayout(row)

        if not settings.CONFIG.exists():
            self.add_line("NOVA", "Welcome! Say 'Nova' then a command, or type below. Click Settings to add an AI key "
                                  "(for questions) and Spotify details. Apps, volume, reminders and files work without them.")
        self.worker = Worker()
        self.worker.status.connect(self.set_status)
        self.worker.log.connect(self.add_line)
        self.worker.quit_app.connect(QApplication.quit)
        self.worker.start()

    def set_status(self, s):
        self.orb.state = s
        self.label.setText({"loading": "Loading...", "listening": "Listening for 'Nova'",
                            "thinking": "Thinking...", "speaking": "Speaking..."}.get(s, s))

    def add_line(self, who, text):
        self.view.append(f"<b>{who}:</b> {text}")

    def send(self):
        text = self.input.text().strip()
        if text:
            self.input.clear()
            self.worker.submit(text)

    def closeEvent(self, e):
        self.worker.alive = False
        self.worker.wait(3000)
        e.accept()


if __name__ == "__main__":
    if sys.platform != "win32":
        sys.exit("NOVA currently supports Windows only.")
    app = QApplication(sys.argv)
    win = Window()
    win.show()
    sys.exit(app.exec())
