"""
Natural-language file search.
  "find the invoice I downloaded last week"    "open my latest resume"
  "find my budget spreadsheet"    "search my computer for holiday photos"    "open downloads"
Searches file NAMES, types and dates in your own folders. File contents are never read,
and nothing here touches the network. The index lives in memory only.
"""
import difflib
import os
import re
import subprocess
import threading
import time
from collections import namedtuple
from datetime import datetime, timedelta
from pathlib import Path

import settings

HOME = Path.home()
FOLDERS = {n: HOME / n.capitalize() for n in ("downloads", "documents", "desktop", "pictures", "videos", "music")}
SKIP_DIRS = {"node_modules", "__pycache__", "venv", ".venv", "site-packages", "appdata", "$recycle.bin"}
SKIP_EXT = {".ini", ".tmp", ".db"}

IMG = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".heic"}
TYPES = {
    "pdf": {".pdf"}, "word": {".doc", ".docx"}, "doc": {".doc", ".docx"}, "docx": {".doc", ".docx"},
    "document": {".doc", ".docx", ".pdf", ".txt", ".odt", ".rtf"},
    "spreadsheet": {".xls", ".xlsx", ".csv"}, "excel": {".xls", ".xlsx", ".csv"}, "sheet": {".xls", ".xlsx", ".csv"},
    "csv": {".csv"}, "presentation": {".ppt", ".pptx"}, "powerpoint": {".ppt", ".pptx"}, "ppt": {".ppt", ".pptx"},
    "pptx": {".ppt", ".pptx"}, "slide": {".ppt", ".pptx"}, "photo": IMG, "picture": IMG, "pic": IMG,
    "image": IMG, "screenshot": IMG, "png": {".png"}, "jpg": {".jpg", ".jpeg"}, "jpeg": {".jpg", ".jpeg"},
    "video": {".mp4", ".mkv", ".mov", ".avi", ".webm"}, "movie": {".mp4", ".mkv", ".mov", ".avi"},
    "clip": {".mp4", ".mov", ".webm"}, "song": {".mp3", ".wav", ".flac", ".m4a"},
    "audio": {".mp3", ".wav", ".flac", ".m4a"}, "mp3": {".mp3"}, "text": {".txt"}, "txt": {".txt"},
    "zip": {".zip", ".rar", ".7z"}, "archive": {".zip", ".rar", ".7z"},
}
STOP = set("""the a an my me i of for from in on to please that which about called named file files folder with
and is s are was it its show find locate search where open what whats downloaded saved created modified
made got""".split())

Entry = namedtuple("Entry", "path name stem ext mtime folder size")
Spec = namedtuple("Spec", "words exts since until folder latest")

_cache, _built, _lock = None, 0.0, threading.Lock()


# ---------------------------------------------------------------- index (in memory)
def _norm(stem):
    return re.sub(r"[_\-.]+", " ", stem.lower())


def _entry(e, parent):
    stem, ext = os.path.splitext(e.name)
    if ext.lower() in SKIP_EXT:
        return None
    st = e.stat()
    return Entry(e.path, e.name, _norm(stem), ext.lower(), st.st_mtime, os.path.basename(parent), st.st_size)


def _roots():
    cfg = settings.load().get("search_folders")
    if cfg:
        return [Path(p).expanduser() for p in cfg]
    roots = [p for p in FOLDERS.values() if p.exists()]
    return roots + list(HOME.glob("OneDrive*"))


def _build():
    out, seen, deadline = {}, set(), time.time() + 25
    for root in _roots():
        stack = [str(root)]
        while stack and len(out) < 400_000 and time.time() < deadline:
            d = stack.pop()
            real = os.path.realpath(d)
            if real in seen:
                continue
            seen.add(real)
            try:
                with os.scandir(d) as it:
                    for e in it:
                        if e.name.startswith(".") or e.name.lower() in SKIP_DIRS:
                            continue
                        try:
                            if e.is_dir(follow_symlinks=False):
                                stack.append(e.path)
                            elif e.is_file():
                                ent = _entry(e, d)
                                if ent:
                                    out[ent.path] = ent
                        except OSError:
                            continue
            except OSError:
                continue
    return out


def _refresh_recent(cache):
    """Pick up files that appeared since the last scan (top level of the busiest folders)."""
    for name in ("downloads", "desktop", "documents"):
        try:
            with os.scandir(FOLDERS[name]) as it:
                for e in it:
                    if e.is_file() and not e.name.startswith("."):
                        ent = _entry(e, str(FOLDERS[name]))
                        if ent:
                            cache[ent.path] = ent
        except OSError:
            pass


def _entries():
    global _cache, _built
    with _lock:
        if _cache is None or time.time() - _built > 600:
            _cache, _built = _build(), time.time()
        _refresh_recent(_cache)
        return list(_cache.values())


def warm():
    """Build the index in the background so the first search is fast."""
    threading.Thread(target=_entries, daemon=True).start()


# ---------------------------------------------------------------- understanding the request
def parse(q, now=None):
    now = now or datetime.now()
    q = q.lower().replace("'s", " ")
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    monday = today - timedelta(days=today.weekday())
    since = until = folder = None
    latest = False

    def take(pattern):
        nonlocal q
        q, n = re.subn(pattern, " ", q)
        return n > 0

    if take(r"\blast week\b"):
        since, until = monday - timedelta(days=7), monday
    elif take(r"\bthis week\b"):
        since = monday
    elif take(r"\blast month\b"):
        first = today.replace(day=1)
        since, until = (first - timedelta(days=1)).replace(day=1), first
    elif take(r"\bthis month\b"):
        since = today.replace(day=1)
    elif take(r"\byesterday\b"):
        since, until = today - timedelta(days=1), today
    elif take(r"\btoday\b"):
        since = today
    elif take(r"\b(recent|recently)\b") and "most recent" not in q:
        since = now - timedelta(days=14)
    if take(r"\b(latest|newest|most recent|last)\b"):
        latest = True
    m = re.search(r"\b(?:in|from|on)\s+(?:my\s+|the\s+)?(downloads|documents|desktop|pictures|videos|music)\b", q)
    if m:
        folder = FOLDERS[m.group(1)]
        q = q.replace(m.group(0), " ")
    elif take(r"\bdownload(?:s|ed)?\b"):
        folder = FOLDERS["downloads"]

    exts, words = set(), []
    for t in re.findall(r"[a-z0-9]+", q):
        key = t[:-1] if t.endswith("s") and t[:-1] in TYPES else t
        if key in TYPES:
            exts |= TYPES[key]
        elif t not in STOP and (len(t) > 1 or t.isdigit()):
            words.append(t)
    return Spec(words, exts, since, until, folder, latest)


# ---------------------------------------------------------------- searching
def search(spec, limit=5, strict=False):
    pool = _entries()
    if spec.folder:
        prefix = str(spec.folder).lower() + os.sep
        pool = [e for e in pool if e.path.lower().startswith(prefix)]
    if spec.exts:
        pool = [e for e in pool if e.ext in spec.exts]
    if spec.since:
        pool = [e for e in pool if e.mtime >= spec.since.timestamp()]
    if spec.until:
        pool = [e for e in pool if e.mtime < spec.until.timestamp()]

    scored = [(0, e) for e in pool]
    if spec.words:
        need = len(spec.words)

        def count(alts):
            return [(sum(1 for w in spec.words if w in e.stem or any(a in e.stem for a in alts.get(w, ()))), e)
                    for e in pool]

        scored = [x for x in count({}) if x[0] == need]
        if not scored and need > 1 and not strict:
            scored = [x for x in count({}) if x[0] >= 1]
        if not scored and not strict:  # typo-tolerant pass, for speech-to-text slips like "resumay"
            tokens = {t for e in pool for t in e.stem.split() if len(t) >= 4}
            alts = {w: difflib.get_close_matches(w, tokens, n=5, cutoff=0.75) for w in spec.words if len(w) >= 4}
            scored = [x for x in count(alts) if x[0] >= 1]
    if spec.latest or not spec.words:
        scored.sort(key=lambda x: -x[1].mtime)
    else:
        scored.sort(key=lambda x: (-x[0], -x[1].mtime))
    return [e for _, e in scored[:limit]], len(scored)


# ---------------------------------------------------------------- doing something with it
def _reveal(path):
    subprocess.Popen(["explorer", "/select,", path])


def _say(e):
    return re.sub(r"\s+", " ", e.stem).strip() + (e.ext if e.ext else "")


def run(query, action="find", quiet=False, strict=False):
    hits, total = search(parse(query), strict=strict)
    if not hits:
        return None if quiet else "I couldn't find any matching files."
    best = hits[0]
    if action == "open":
        os.startfile(best.path)
        return f"Opening {_say(best)}."
    _reveal(best.path)
    more = f" I found {total} matches." if total > 1 else ""
    return f"The best match is {_say(best)}, in {best.folder}.{more} I've shown it in File Explorer."


def route(c):
    """c is the cleaned command. Returns a reply, or None if it isn't a file request."""
    m = re.match(r"^open (?:my |the )?(downloads|documents|desktop|pictures|videos|music)(?: folder)?$", c)
    if m:
        os.startfile(str(FOLDERS[m.group(1)]))
        return f"Opening your {m.group(1)} folder."
    m = re.match(r"^search (?:my |the )?(?:computer|pc|laptop|files|documents|downloads) for (.+)", c)
    if m:
        return run(m.group(1), "find")
    m = re.match(r"^(?:find|locate|where is|where's|where s|show me) (.+)", c)
    if m:
        spec = parse(m.group(1))
        if spec.exts or spec.latest or spec.since or spec.folder or re.search(r"\b(files?|my)\b", c):
            return run(m.group(1), "find")
        # No file-like hint: only answer if a file name really matches, else let the AI take the question.
        return run(m.group(1), "find", quiet=True, strict=True)
    m = re.match(r"^open (.+)", c)
    if m:
        spec = parse(m.group(1))
        if spec.exts or spec.latest or spec.since or re.search(r"\bfiles?\b", c):
            return run(m.group(1), "open")
    return None
