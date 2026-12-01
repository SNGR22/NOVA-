"""
Spotify control for NOVA, via the Spotify Web API (spotipy).

Needs: Spotify Premium, plus a free developer app (see config.example.json).
"""
import difflib
import json
import os
import time
import urllib.parse
from pathlib import Path

import settings

CONFIG = settings.CONFIG
TOKEN_CACHE = settings.DATA_DIR / ".spotify_token"
SCOPES = (
    "user-modify-playback-state user-read-playback-state "
    "user-read-currently-playing playlist-read-private"
)
REDIRECT_URI = "http://127.0.0.1:8888/callback"

_sp = None


class NotLinked(Exception):
    pass


def _linked():
    try:
        cid = json.loads(CONFIG.read_text()).get("spotify_client_id", "")
        return bool(cid) and not cid.startswith("PASTE")
    except Exception:
        return False


def _token_path():
    TOKEN_CACHE.parent.mkdir(parents=True, exist_ok=True)
    return TOKEN_CACHE


def _client():
    global _sp
    if _sp:
        return _sp
    if not _linked():
        raise NotLinked()
    import spotipy
    from spotipy.oauth2 import SpotifyOAuth

    cfg = json.loads(CONFIG.read_text())
    _sp = spotipy.Spotify(
        auth_manager=SpotifyOAuth(
            client_id=cfg["spotify_client_id"],
            client_secret=cfg["spotify_client_secret"],
            redirect_uri=REDIRECT_URI,
            scope=SCOPES,
            cache_path=str(_token_path()),
        )
    )
    return _sp


def _safe(fn):
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except NotLinked:
            return "Spotify isn't linked yet. Copy config.example.json to config.json and add your keys."
        except Exception as e:  # spotipy raises SpotifyException with the reason in the text
            msg = str(e)
            if "PREMIUM_REQUIRED" in msg:
                return "Spotify only lets apps control playback on a Premium account."
            return "Spotify gave me an error: " + msg.splitlines()[0][:100]

    return wrapper


def _device_id(sp):
    """Find a Spotify device; launch the desktop app if none is running."""
    for attempt in range(8):
        devices = sp.devices()["devices"]
        if devices:
            active = [d for d in devices if d["is_active"]]
            return (active or devices)[0]["id"]
        if attempt == 0:
            os.startfile("spotify:")  # opens the Spotify desktop app
        time.sleep(2)
    return None


def _find_playlist(sp, query):
    q = query.lower()
    mine = [p for p in sp.current_user_playlists(limit=50)["items"] if p]
    for p in mine:
        if q in p["name"].lower():
            return p
    close = difflib.get_close_matches(q, [p["name"].lower() for p in mine], n=1, cutoff=0.6)
    if close:
        return next(p for p in mine if p["name"].lower() == close[0])
    found = [p for p in sp.search(q=query, type="playlist", limit=5)["playlists"]["items"] if p]
    return found[0] if found else None


@_safe
def play(query, kind="track"):
    if not _linked():
        os.startfile("spotify:search:" + urllib.parse.quote(query))
        return "Spotify isn't linked yet, so I only opened a search. Add your keys to config.json to auto-play."
    sp = _client()
    device = _device_id(sp)
    if not device:
        return "I couldn't find a Spotify device. Open Spotify once and try again."

    if kind == "playlist":
        p = _find_playlist(sp, query)
        if not p:
            return f"I couldn't find a playlist called {query}."
        sp.start_playback(device_id=device, context_uri=p["uri"])
        return f"Playing your playlist {p['name']}."

    if kind == "album":
        items = [a for a in sp.search(q=query, type="album", limit=5)["albums"]["items"] if a]
        if not items:
            return f"I couldn't find an album called {query}."
        a = items[0]
        sp.start_playback(device_id=device, context_uri=a["uri"])
        return f"Playing the album {a['name']} by {a['artists'][0]['name']}."

    items = [t for t in sp.search(q=query, type="track", limit=5)["tracks"]["items"] if t]
    if not items:
        return f"I couldn't find a song called {query}."
    t = items[0]
    sp.start_playback(device_id=device, uris=[t["uri"]])
    return f"Playing {t['name']} by {t['artists'][0]['name']}."


@_safe
def control(action):
    sp = _client()
    if action == "pause":
        sp.pause_playback()
        return "Paused."
    if action == "resume":
        sp.start_playback()
        return "Resuming."
    if action == "next":
        sp.next_track()
        return "Skipping."
    if action == "previous":
        sp.previous_track()
        return "Going back."
    if action == "now":
        cur = sp.current_user_playing_track()
        if not cur or not cur.get("item"):
            return "Nothing is playing right now."
        return f"This is {cur['item']['name']} by {cur['item']['artists'][0]['name']}."
    return "I don't know that music command."
