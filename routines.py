"""
Workspace routines, defined in config.json under "routines":
  "routines": {"programming": {"apps": ["visual studio code", "chrome"], "folders": ["~/Projects/app"],
               "urls": ["https://docs.python.org"], "playlist": "Deep Focus", "volume": 30}}
Say "prepare my workspace for programming" or "start programming mode".
"""
import difflib
import os
import re
import time
import webbrowser

import settings

HOOKS = {}  # filled in by skills.py: open_app, volume, play


def _routines():
    return settings.load().get("routines", {})


def _match(name):
    names = list(_routines())
    exact = next((n for n in names if name == n.lower() or (len(name) >= 3 and (name in n.lower() or n.lower() in name))), None)
    if exact:
        return exact
    hit = difflib.get_close_matches(name, [n.lower() for n in names], n=1, cutoff=0.8)
    return next((n for n in names if n.lower() == hit[0]), None) if hit else None


def run(name):
    key = _match(name.lower().strip())
    if not key:
        known = ", ".join(_routines()) or "none yet"
        return f"I don't have a routine called {name}. Your routines: {known}. Add more under routines in config.json."
    r = _routines()[key]
    for app in r.get("apps", []):
        HOOKS["open_app"](app.lower())
        time.sleep(0.5)
    for folder in r.get("folders", []):
        try:
            os.startfile(os.path.expanduser(folder))
        except OSError:
            pass
    for url in r.get("urls", []):
        webbrowser.open(url)
    if r.get("volume") is not None:
        HOOKS["volume"](f"volume {int(r['volume'])}")
    if r.get("playlist"):
        HOOKS["play"](r["playlist"], "playlist")
    elif r.get("song"):
        HOOKS["play"](r["song"], "track")
    def count(k, one, many):
        n = len(r.get(k, []))
        return f"{n} {one if n == 1 else many}"

    return (f"Starting your {key} workspace: {count('apps', 'app', 'apps')}, "
            f"{count('folders', 'folder', 'folders')} and {count('urls', 'site', 'sites')}.")


def handle(c):
    """c is the cleaned command. Returns a reply or None."""
    if re.match(r"^(?:list|what are) my (?:routines|workspaces)$", c):
        names = ", ".join(_routines())
        return f"Your routines are: {names}." if names else "You haven't set up any routines yet. Add them under routines in config.json."
    m = re.match(r"^(?:prepare|set up|setup|start|get|open) my workspace for (.+)$", c)
    if m:
        return run(m.group(1))
    m = re.match(r"^(?:start|run|activate|launch|begin|switch to) (?:my |the )?(.+?) (?:mode|routine|workspace)$", c)
    if m and _match(m.group(1)):  # only claim it if it's one of your routines
        return run(m.group(1))
    return None
