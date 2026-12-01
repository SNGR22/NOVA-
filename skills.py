"""NOVA skills. handle(text) -> (reply, keep_running). Add new commands here."""
import datetime
import difflib
import json
import os
import re
import subprocess
import time
import urllib.parse
import webbrowser
from pathlib import Path

import ai
import docs
import files
import memory
import music
import reminders
import routines
import settings
import system_tools

BUILTIN_APPS = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "paint": "mspaint.exe",
    "file explorer": "explorer.exe",
    "explorer": "explorer.exe",
    "command prompt": "cmd.exe",
    "task manager": "taskmgr.exe",
    "settings": "ms-settings:",
    "camera": "microsoft.windows.camera:",
}
# Never close these (NOVA itself runs as python).
PROTECTED = {"explorer", "svchost", "winlogon", "csrss", "system", "python", "pythonw", "nova"}

_apps = None


# ------------------------------------------------------------ apps
def _app_index():
    global _apps
    if _apps is None:
        _apps = {}
        for base in (os.environ.get("PROGRAMDATA", ""), os.environ.get("APPDATA", "")):
            root = Path(base) / "Microsoft/Windows/Start Menu/Programs"
            if root.exists():
                for lnk in root.rglob("*.lnk"):
                    _apps[lnk.stem.lower()] = lnk
    return _apps


def open_app(name):
    if name in BUILTIN_APPS:
        os.startfile(BUILTIN_APPS[name])
        return f"Opening {name}."
    apps = _app_index()
    key = next((k for k in apps if name == k or name in k), None)
    if key is None:
        close = difflib.get_close_matches(name, apps.keys(), n=1, cutoff=0.6)
        key = close[0] if close else None
    if key:
        os.startfile(apps[key])
        return f"Opening {key}."
    return f"Sorry, I couldn't find an app called {name}."


def close_app(name):
    import psutil

    running = {}
    for p in psutil.process_iter(["name"]):
        n = p.info["name"] or ""
        running[n.lower().removesuffix(".exe")] = n
    key = next((k for k in running if name == k or (len(name) > 2 and name in k)), None)
    if key is None:
        close = difflib.get_close_matches(name, running.keys(), n=1, cutoff=0.75)
        key = close[0] if close else None
    if key is None:
        return f"I don't see {name} running."
    if key in PROTECTED:
        return "I'd rather not close that one."
    subprocess.run(["taskkill", "/IM", running[key]], capture_output=True)  # polite close
    return f"Closing {key}."


# ------------------------------------------------------------ system
def _level(c):
    m = re.search(r"\b(\d{1,3})\b", c)
    return min(int(m.group(1)), 100) if m else None


def _step(c, cur):
    if re.search(r"\b(up|louder|brighter|increase|raise|higher)\b", c):
        return cur + 10
    if re.search(r"\b(down|quieter|dimmer|lower|decrease|reduce|dim)\b", c):
        return cur - 10
    return None


def volume(c):
    from ctypes import POINTER, cast

    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

    dev = AudioUtilities.GetSpeakers()
    if hasattr(dev, "EndpointVolume"):  # newer pycaw
        vol = dev.EndpointVolume
    else:
        vol = cast(dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None), POINTER(IAudioEndpointVolume))

    if "unmute" in c:
        vol.SetMute(0, None)
        return "Unmuted."
    if "mute" in c:
        vol.SetMute(1, None)
        return "Muted."
    cur = round(vol.GetMasterVolumeLevelScalar() * 100)
    n = _level(c)
    if n is None:
        n = _step(c, cur)
    if n is None:
        return f"The volume is at {cur} percent."
    n = max(0, min(100, n))
    vol.SetMute(0, None)
    vol.SetMasterVolumeLevelScalar(n / 100, None)
    return f"Volume set to {n} percent."


def brightness(c):
    import screen_brightness_control as sbc

    cur = sbc.get_brightness()[0]
    n = _level(c)
    if n is None:
        n = _step(c, cur)
    if n is None:
        return f"Brightness is at {cur} percent."
    n = max(0, min(100, n))
    sbc.set_brightness(n)
    return f"Brightness set to {n} percent."


# ------------------------------------------------------------ BitChord
# BitChord has no public API or command line, so NOVA can only (a) press the Windows
# media keys and (b) optionally type into its search box, using shortcuts you set in config.json.
CONFIG = settings.CONFIG
MEDIA_KEYS = {"pause": 0xB3, "resume": 0xB3, "next": 0xB0, "previous": 0xB1}
_player = "spotify"  # which player pause/next/previous should control


def media_key(action):
    import ctypes

    vk = MEDIA_KEYS[action]
    ctypes.windll.user32.keybd_event(vk, 0, 0, 0)
    ctypes.windll.user32.keybd_event(vk, 0, 2, 0)  # key up


def player_control(action):
    if _player == "bitchord":
        if action == "now":
            return "I can't read what BitChord is playing yet."
        media_key(action)  # pause and resume are the same toggle key
        return {"pause": "Paused.", "resume": "Resuming.", "next": "Skipping.", "previous": "Going back."}[action]
    return music.control(action)


def bitchord_play(query):
    global _player
    import psutil

    if not any("bitchord" in k for k in _app_index()):
        return "I couldn't find BitChord in your Start Menu."
    cfg = {}
    if CONFIG.exists():
        cfg = json.loads(CONFIG.read_text()).get("bitchord", {})
    running = any("bitchord" in (p.info["name"] or "").lower() for p in psutil.process_iter(["name"]))
    if not running:
        open_app("bitchord")
        time.sleep(cfg.get("startup_delay", 6))
    hotkey = cfg.get("search_hotkey", "")
    if not hotkey:
        return "BitChord is open. Set its search shortcut in config.json and I can search for songs in it."

    import pyautogui
    import pygetwindow as gw

    wins = gw.getWindowsWithTitle("BitChord")
    if not wins:
        return "I couldn't find the BitChord window."
    try:
        wins[0].restore()
        wins[0].activate()
    except Exception:
        pass
    time.sleep(1)
    active = gw.getActiveWindow()
    if not active or "bitchord" not in active.title.lower():  # never type into some other app
        return "BitChord isn't in front, so I didn't type anything."
    pyautogui.hotkey(*hotkey.split("+"))
    time.sleep(0.5)
    pyautogui.write(query, interval=0.02)
    time.sleep(cfg.get("results_delay", 2))
    for key in cfg.get("after_search_keys", ["enter"]):
        pyautogui.press(key)
        time.sleep(0.5)
    _player = "bitchord"
    return f"Searching BitChord for {query}."


# ------------------------------------------------------------ router
def handle(text):
    global _player
    c = re.sub(r"[^\w\s']", " ", text.lower())
    c = " ".join(c.split())
    c = re.sub(r"\bbit\s*(chords?|cords?|court)\b", "bitchord", c)
    if not c:
        return "", True

    if re.search(r"\b(goodbye|bye bye|stop listening|shut down nova|exit nova|quit nova)\b", c):
        return "Goodbye!", False

    reply = reminders.handle(text)
    if reply is not None:
        return reply, True

    for handler, arg in ((memory.handle, text), (routines.handle, c), (docs.route, c), (system_tools.route, c)):
        reply = handler(arg)
        if reply is not None:
            return reply, True

    if re.search(r"\b(what time|the time|time is it)\b", c):
        return "It's " + datetime.datetime.now().strftime("%I:%M %p").lstrip("0") + ".", True
    if re.search(r"\b(the date|what day|today's date|day is it)\b", c):
        return "Today is " + datetime.datetime.now().strftime("%A, %B %d") + ".", True

    # media controls
    if re.fullmatch(r"(pause|stop)( the)?( music| song)?", c):
        return player_control("pause"), True
    if c == "play" or re.fullmatch(r"(resume|continue|unpause)( the)?( music| song)?", c):
        return player_control("resume"), True
    if re.fullmatch(r"(next|skip)( the)?( song| track)?", c):
        return player_control("next"), True
    if re.fullmatch(r"(previous|last|go back)( song| track)?", c):
        return player_control("previous"), True
    if re.search(r"\bwhat('s| is) (this song|playing)\b|\bwhat song\b", c):
        return player_control("now"), True

    # system controls
    if re.search(r"\b(volume|mute|unmute|louder|quieter)\b", c):
        return volume(c), True
    if re.search(r"\b(brightness|brighter|dimmer)\b", c):
        return brightness(c), True

    reply = files.route(c)
    if reply is not None:
        return reply, True

    # play / open music (Spotify)
    m = re.match(r"^(play|put on|open|start)\s+(.+)", c)
    if m:
        verb, rest = m.groups()
        target = "bitchord" if re.search(r"\s+(on|in|with|using)\s+bitchord$", rest) else "spotify"
        rest = re.sub(r"\s+(on|in|with|using)\s+(spotify|bitchord)$", "", rest)
        rest = re.sub(r"\s+and\s+(start\s+)?play(ing)?(\s+it)?$", "", rest)
        kind = "playlist" if re.search(r"\bplaylist\b", rest) else "album" if re.search(r"\balbum\b", rest) else "track"
        if rest not in ("spotify", "bitchord") and (kind != "track" or verb in ("play", "put on")):
            if kind == "track":
                rest = re.sub(r"\s+by\s+", " ", rest)
            else:
                rest = re.sub(r"\b(my|the|a|playlist|album)\b", " ", rest)
            rest = " ".join(rest.split())
            if rest:
                if target == "bitchord":
                    return bitchord_play(rest), True
                _player = "spotify"
                return music.play(rest, kind), True

    m = re.match(r"^(open|launch|start|play)\s+(.+)", c)
    if m:
        reply = open_app(m.group(2))
        if reply.startswith("Sorry"):  # not an app, so maybe a file
            reply = files.run(m.group(2), "open", quiet=True) or reply.replace("an app", "an app or file")
        return reply, True

    m = re.match(r"^(close|quit|kill)\s+(.+)", c)
    if m:
        return close_app(m.group(2)), True

    m = re.match(r"^(search|google|look up)( for)?\s+(.+)", c)
    if m:
        webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote(m.group(3)))
        return f"Searching for {m.group(3)}.", True

    import agent_tools  # imported here to avoid a circular import

    return ai.ask(text, tools=agent_tools.specs(), call_tool=agent_tools.call), True


routines.HOOKS.update(open_app=open_app, volume=volume, play=music.play)
