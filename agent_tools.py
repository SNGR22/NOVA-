"""
The tools the AI can use to act on your PC when a request doesn't match a built-in command,
e.g. "get me ready for my 2 pm lecture". Only safe, reversible actions are exposed:
nothing here deletes, moves or overwrites files.
"""
import datetime as dt
import webbrowser
import urllib.parse

import docs
import files
import memory
import music
import reminders
import routines
import skills
import system_tools


def _obj(props, required=()):
    return {"type": "object", "properties": props, "required": list(required)}


S = {"type": "string"}
NOARGS = _obj({})


def _volume(action, percent=None):
    cmd = {"up": "volume up", "down": "volume down", "mute": "mute", "unmute": "unmute"}.get(action)
    return skills.volume(cmd or f"volume {percent if percent is not None else ''}")


def _brightness(action, percent=None):
    cmd = {"up": "brightness up", "down": "brightness down"}.get(action)
    return skills.brightness(cmd or f"brightness {percent if percent is not None else ''}")


def _play(query, kind="track", app="spotify"):
    return skills.bitchord_play(query) if app == "bitchord" else music.play(query, kind)


TOOLS = [
    ("open_app", "Open an application by name.", _obj({"name": S}, ["name"]), lambda name: skills.open_app(name.lower())),
    ("close_app", "Politely close a running application by name.", _obj({"name": S}, ["name"]), lambda name: skills.close_app(name.lower())),
    ("set_volume", "Change the system volume.", _obj({"action": {"type": "string", "enum": ["set", "up", "down", "mute", "unmute"]},
                                                  "percent": {"type": "integer"}}, ["action"]), _volume),
    ("set_brightness", "Change the screen brightness.", _obj({"action": {"type": "string", "enum": ["set", "up", "down"]},
                                                           "percent": {"type": "integer"}}, ["action"]), _brightness),
    ("find_files", "Find a file by name, type or date, or open it. Searches file names only.",
     _obj({"query": S, "open": {"type": "boolean"}}, ["query"]), lambda query, open=False: files.run(query, "open" if open else "find")),
    ("summarize_file", "Read a PDF, Word or text file and summarize it.", _obj({"query": S}, ["query"]), docs.summarize),
    ("add_reminder", "Add a reminder or task. 'when' is natural language like 'tomorrow at 9 am', or empty for a plain task.",
     _obj({"task": S, "when": S}, ["task"]), lambda task, when="": reminders._remember(f"to {task} {when}", dt.datetime.now())),
    ("list_reminders", "Read the user's reminders and tasks.", NOARGS, lambda: reminders.handle("what's on my list")),
    ("complete_reminder", "Mark a reminder or task as done.", _obj({"task": S}, ["task"]), lambda task: reminders.handle(f"mark {task} as done")),
    ("play_music", "Play a song, album or playlist on Spotify (or BitChord).",
     _obj({"query": S, "kind": {"type": "string", "enum": ["track", "playlist", "album"]},
           "app": {"type": "string", "enum": ["spotify", "bitchord"]}}, ["query"]), _play),
    ("music_control", "Pause, resume, skip or go back, or say what is playing.",
     _obj({"action": {"type": "string", "enum": ["pause", "resume", "next", "previous", "now"]}}, ["action"]), skills.player_control),
    ("run_routine", "Start one of the user's workspace routines (apps, folders, sites, music).", _obj({"name": S}, ["name"]), routines.run),
    ("pc_health", "Report CPU, memory, disk and startup apps to diagnose a slow PC.", NOARGS, system_tools.health_report),
    ("storage_report", "Report which folders use the most storage.", NOARGS, system_tools.storage_report),
    ("find_duplicates", "Find duplicate files (reports only, deletes nothing).", NOARGS, system_tools.find_duplicates),
    ("take_screenshot", "Save a screenshot to the Pictures folder.", NOARGS, system_tools.take_screenshot),
    ("set_theme", "Switch Windows between dark and light mode.", _obj({"mode": {"type": "string", "enum": ["dark", "light"]}}, ["mode"]),
     lambda mode: system_tools.set_theme(mode == "dark")),
    ("look_at_screen", "Take one screenshot of the main screen and answer a question about it.", _obj({"question": S}, ["question"]),
     system_tools.look_at_screen),
    ("remember", "Save a fact the user asked you to remember.", _obj({"fact": S}, ["fact"]), memory.add),
    ("recall", "Look up what the user asked you to remember.", _obj({"query": S}), memory.recall),
    ("current_time", "Get the current date and time.", NOARGS, lambda: dt.datetime.now().strftime("%A, %B %d, %Y, %I:%M %p")),
    ("web_search", "Open a Google search in the browser.", _obj({"query": S}, ["query"]),
     lambda query: (webbrowser.open("https://www.google.com/search?q=" + urllib.parse.quote(query)), f"Searching for {query}.")[1]),
]
_BY_NAME = {t[0]: t for t in TOOLS}


def specs():
    return [{"name": n, "description": d, "schema": s} for n, d, s, _ in TOOLS]


def call(name, args):
    tool = _BY_NAME.get(name)
    if not tool:
        return f"Unknown tool {name}."
    try:
        return str(tool[3](**args))[:1500]
    except Exception as e:
        return f"That failed: {e}"
