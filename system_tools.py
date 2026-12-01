"""
PC health, storage, duplicate files, screenshots, dark mode and screen help.
Everything here runs locally except look_at_screen, which sends ONE screenshot to your AI
provider, and only when you ask ("what's on my screen?").
"""
import base64
import hashlib
import io
import os
import re
import time
from collections import defaultdict
from datetime import datetime

import ai
import files
import settings

GB = 1024 ** 3


def _size(n):
    return f"{n / GB:.1f} gigabytes" if n >= GB else f"{max(1, round(n / 1_000_000))} megabytes"


# ---------------------------------------------------------------- PC health
def _startup_count():
    try:
        import winreg
    except ImportError:
        return None
    n, path = 0, r"Software\Microsoft\Windows\CurrentVersion\Run"
    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(hive, path) as key:
                n += winreg.QueryInfoKey(key)[1]
        except OSError:
            pass
    return n


def health():
    import psutil

    procs = list(psutil.process_iter(["name"]))
    for p in procs:  # prime the CPU counters, then measure over one second
        try:
            p.cpu_percent(None)
        except psutil.Error:
            pass
    cpu = psutil.cpu_percent(interval=1)
    cpu_by, mem_by = defaultdict(float), defaultdict(int)
    for p in procs:
        try:
            name = (p.info["name"] or "?").lower().removesuffix(".exe")
            cpu_by[name] += p.cpu_percent(None) / (psutil.cpu_count() or 1)
            mem_by[name] += p.memory_info().rss
        except psutil.Error:
            pass
    drive = os.environ.get("SystemDrive", "C:") + "\\"
    try:
        disk = psutil.disk_usage(drive)
    except OSError:
        disk = psutil.disk_usage("/")
    battery = psutil.sensors_battery() if hasattr(psutil, "sensors_battery") else None
    return {
        "cpu": round(cpu), "ram": round(psutil.virtual_memory().percent), "drive": drive[:2],
        "disk_pct": round(disk.percent), "disk_free_gb": round(disk.free / GB),
        "top_mem": sorted(mem_by.items(), key=lambda x: -x[1])[:3],
        "top_cpu": sorted(cpu_by.items(), key=lambda x: -x[1])[:2],
        "startup": _startup_count(),
        "battery": (round(battery.percent), battery.power_plugged) if battery else None,
    }


def health_report():
    h = health()
    text = (f"CPU is at {h['cpu']} percent, memory at {h['ram']} percent, and drive {h['drive']} "
            f"has {h['disk_free_gb']} gigabytes free.")
    issues = []
    if h["ram"] > 85:
        issues.append("memory is nearly full, mostly used by " + ", ".join(f"{n} ({b / GB:.1f} gigabytes)" for n, b in h["top_mem"][:2]))
    if h["cpu"] > 70 and h["top_cpu"]:
        issues.append(f"{h['top_cpu'][0][0]} is using a lot of processor power")
    if h["disk_pct"] > 90 or h["disk_free_gb"] < 15:
        issues.append("your drive is almost full")
    if h["startup"] and h["startup"] > 15:
        issues.append(f"{h['startup']} apps start with Windows")
    if h["battery"] and not h["battery"][1] and h["battery"][0] < 20:
        issues.append("the battery is low and unplugged")
    if issues:
        return text + " Possible causes: " + "; ".join(issues) + "."
    return text + f" Nothing looks wrong. The biggest memory user is {h['top_mem'][0][0]}." if h["top_mem"] else text


# ---------------------------------------------------------------- storage and duplicates
def storage_report(seconds=20):
    deadline, sizes = time.time() + seconds, {}
    for name, root in files.FOLDERS.items():
        total, stack = 0, [str(root)]
        while stack and time.time() < deadline:
            try:
                with os.scandir(stack.pop()) as it:
                    for e in it:
                        try:
                            if e.is_dir(follow_symlinks=False):
                                stack.append(e.path)
                            elif e.is_file():
                                total += e.stat().st_size
                        except OSError:
                            pass
            except OSError:
                pass
        sizes[name] = total
    top = sorted(sizes.items(), key=lambda x: -x[1])[:3]
    parts = [f"{n.capitalize()} at {_size(s)}" for n, s in top if s > 0]
    return "Your biggest folders are " + ", ".join(parts) + "." if parts else "I couldn't measure your folders."


def _hash(path):
    h = hashlib.blake2b()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
    except OSError:
        return None
    return h.hexdigest()


def find_duplicates(seconds=30):
    deadline, by_size = time.time() + seconds, defaultdict(list)
    for e in files._entries():
        if e.size >= 50_000:
            by_size[e.size].append(e)
    groups = []
    for size, ents in by_size.items():
        if len(ents) < 2 or time.time() > deadline:
            continue
        by_hash = defaultdict(list)
        for e in ents:
            h = _hash(e.path)
            if h:
                by_hash[h].append(e)
        groups += [(size, g) for g in by_hash.values() if len(g) > 1]
    if not groups:
        return "I didn't find any duplicate files in your usual folders."
    groups.sort(key=lambda g: -g[0] * (len(g[1]) - 1))
    wasted = sum(s * (len(g) - 1) for s, g in groups)
    report = settings.DATA_DIR / "duplicates.txt"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text("\n\n".join(f"{s / 1_000_000:.1f} MB each:\n" + "\n".join(e.path for e in g) for s, g in groups))
    files._reveal(str(report))
    size, g = groups[0]
    return (f"I found {len(groups)} set{'s' if len(groups) != 1 else ''} of duplicate files wasting {_size(wasted)}. "
            f"The biggest is {files._say(g[0])}, with {len(g)} copies. I saved the full list and haven't deleted anything.")


# ---------------------------------------------------------------- screenshots, theme, screen help
def take_screenshot():
    from PIL import ImageGrab

    folder = files.FOLDERS["pictures"] / "Screenshots"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"NOVA_{datetime.now():%Y%m%d_%H%M%S}.png"
    ImageGrab.grab(all_screens=True).save(path)
    return "Screenshot saved in your Pictures, Screenshots folder."


def set_theme(dark):
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
                        0, winreg.KEY_SET_VALUE) as key:
        for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
            winreg.SetValueEx(key, name, 0, winreg.REG_DWORD, 0 if dark else 1)
    return "Dark mode is on." if dark else "Light mode is on."


def look_at_screen(question):
    if not ai.configured():
        return "Add an AI key to config.json so I can look at your screen."
    from PIL import ImageGrab

    img = ImageGrab.grab().convert("RGB")  # main screen only
    img.thumbnail((1568, 1568))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=80)
    return ai.ask("This is a screenshot of my screen. " + question, image_b64=base64.b64encode(buf.getvalue()).decode(),
                  keep_history=False)


# ---------------------------------------------------------------- voice routing
def route(c):
    if re.search(r"\b(take|capture|grab) (a |the )?(screenshot|screen shot|screen capture)\b", c):
        return take_screenshot()
    m = re.search(r"\b(dark|light) mode\b", c)
    if m and re.search(r"\b(turn|switch|enable|disable|put|set|go)\b", c):
        dark = m.group(1) == "dark"
        if re.search(r"\b(off|disable)\b", c):
            dark = not dark
        return set_theme(dark)
    if re.search(r"\bwhy is my (computer|pc|laptop) (running )?(so )?(slow|slowly|lagging|laggy)\b|"
                 r"\bhow('s| is) my (computer|pc|laptop)( doing)?\b|\bcheck my (computer|pc|laptop)\b|"
                 r"\b(pc|computer|system) (health|status)\b", c):
        return health_report()
    if re.search(r"\bduplicate (files?|photos?|pictures?|images?)\b", c):
        return find_duplicates()
    if re.search(r"\b(storage|disk space|space on my (drive|disk|pc|computer))\b", c) and re.search(r"\b(what|how|which|check|show|report)\b", c):
        return storage_report()
    if re.search(r"\b(what('s| is)( on| in)? my screen|look at my screen|explain (what('s| is) on )?my screen|"
                 r"explain (this|the) screen|what am i looking at|help me with (this|my screen))\b", c):
        return look_at_screen("Explain what is on it and help me with it. " + c)
    return None
