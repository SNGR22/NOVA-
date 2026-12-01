"""Reads config.json (your private settings and API keys; never commit or share it)."""
import json
import os
import subprocess
import sys
from pathlib import Path

DATA_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "NOVA"  # reminders, memory, config (installed app)
# Packaged app: config lives in %APPDATA%\NOVA. Running from source: next to the code.
CONFIG = DATA_DIR / "config.json" if getattr(sys, "frozen", False) else Path(__file__).with_name("config.json")

DEFAULT_CONFIG = {
    "stt": "google",
    "language": "en-US",
    "ai": {"provider": "anthropic", "api_key": "PASTE_YOUR_API_KEY", "model": "claude-haiku-5-5"},
    "search_folders": [],
    "spotify_client_id": "PASTE_YOUR_CLIENT_ID",
    "spotify_client_secret": "PASTE_YOUR_CLIENT_SECRET",
    "bitchord": {"search_hotkey": "", "after_search_keys": ["enter"], "results_delay": 2, "startup_delay": 6},
    "routines": {
        "programming": {"apps": ["visual studio code", "chrome"], "folders": ["~/Projects"],
                        "urls": ["https://docs.python.org"], "playlist": "Deep Focus", "volume": 30}
    },
}


def load():
    try:
        return json.loads(CONFIG.read_text())
    except Exception:
        return {}


def open_config():
    """Create config.json from the template if needed, then open it in Notepad."""
    if not CONFIG.exists():
        CONFIG.parent.mkdir(parents=True, exist_ok=True)
        CONFIG.write_text(json.dumps(DEFAULT_CONFIG, indent=2))
    subprocess.Popen(["notepad.exe", str(CONFIG)])
