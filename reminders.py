"""
Reminders and a to-do list.
  "remind me to call Sam at 5 pm"      "remind me in 10 minutes to check the oven"
  "remind me tomorrow at 9 to submit the report"      "remind me to buy milk" (no time = task)
  "what's on my list"    "mark buy milk as done"    "delete all my reminders"
Stored locally in %APPDATA%\\NOVA\\reminders.json. Nothing here touches the network.
"""
import datetime as dt
import difflib
import json
import re

import settings

FILE = settings.DATA_DIR / "reminders.json"
_items = None

NUM = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
       "eight": 8, "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20, "thirty": 30,
       "forty five": 45, "sixty": 60}
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
REL = re.compile(r"\bin (half an|an?|\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|fifteen|"
                 r"twenty|thirty|forty[ -]five|sixty)\s*(second|sec|minute|min|hour|hr|day|week)s?\b")
DAY = re.compile(r"\b(day after tomorrow|tomorrow|tonight|today|(?:on |next )?(?:" + "|".join(DAYS) + r"))\b")
CLOCK = re.compile(r"\b(?:at\s+)?(?:(?P<word>noon|midnight)|(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ap>am|pm)?)\b")


# ---------------------------------------------------------------- storage
def _all():
    global _items
    if _items is None:
        try:
            _items = json.loads(FILE.read_text())
        except Exception:
            _items = []
    return _items


def _save():
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(_all(), indent=1))


def _add(text, due):
    _all().append({"text": text, "due": due.isoformat() if due else None, "done": False, "notified": False})
    _save()


# ---------------------------------------------------------------- time parsing
def _norm(s):
    s = s.lower().strip()
    s = re.sub(r"\b([ap])\.\s?m\.?", r"\1m", s)  # p.m. -> pm
    s = re.sub(r"\b(\d{1,2}(?::\d{2})?)\s?([ap])\s?m\b", r"\1 \2m", s)  # 5 p m -> 5 pm
    return s


def _num(w):
    if w == "half an":
        return 0.5
    w = w.replace("-", " ")
    return float(w) if w.replace(".", "", 1).isdigit() else NUM.get(w, 1)


def _cut(s, spans):
    for a, b in sorted(spans, reverse=True):
        s = s[:a] + " " + s[b:]
    return s


def parse_when(s, now):
    """Returns (due datetime or None, the text with the time words removed)."""
    s = _norm(s)
    m = REL.search(s)
    if m:
        unit = m.group(2)
        key = ("seconds" if unit.startswith("sec") else "minutes" if unit.startswith("min")
               else "hours" if unit.startswith(("hour", "hr")) else "days" if unit.startswith("day") else "weeks")
        return now + dt.timedelta(**{key: _num(m.group(1))}), _cut(s, [m.span()])

    day_m = DAY.search(s)
    clock_m = next((m for m in CLOCK.finditer(s)
                    if m.group(0).startswith("at") or m.group("ap") or m.group("m") or m.group("word")), None)
    if not day_m and not clock_m:
        return None, s

    offset, word = None, day_m.group(1) if day_m else None
    if word == "tomorrow":
        offset = 1
    elif word == "day after tomorrow":
        offset = 2
    elif word in ("today", "tonight"):
        offset = 0
    elif word:
        offset = (DAYS.index(re.search("|".join(DAYS), word).group(0)) - now.weekday()) % 7 or 7

    if clock_m and clock_m.group("word"):
        h, mi, certain = (12 if clock_m.group("word") == "noon" else 0), 0, True
    elif clock_m:
        h, mi, ap = int(clock_m.group("h")), int(clock_m.group("m") or 0), clock_m.group("ap")
        if h > 23 or mi > 59:
            return None, s
        certain = bool(ap) or h >= 13 or h == 0
        if ap:
            h = h % 12 + (12 if ap == "pm" else 0)
    else:
        h, mi, certain = (20 if word == "tonight" else 9), 0, True

    am, pm = h % 12, h % 12 + 12
    guess = pm if (h < 7 or h == 12) else am  # "at 5" means 5 pm, "at 9" means 9 am
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    if offset is not None:
        hour = h if certain else (pm if word == "tonight" else guess)
        due = today + dt.timedelta(days=offset, hours=hour, minutes=mi)
        if due <= now and offset == 0:
            due += dt.timedelta(days=1)
    else:
        hours = [h] if certain else [am, pm]
        cands = [today + dt.timedelta(days=d, hours=x, minutes=mi) for d in (0, 1) for x in hours]
        due = next((c for c in cands if c > now), cands[-1])
        if not certain and due.date() > now.date():
            due = today + dt.timedelta(days=1, hours=guess, minutes=mi)
    return due, _cut(s, [x.span() for x in (day_m, clock_m) if x])


def _clean(t):
    t = re.sub(r"\s+", " ", t).strip(" ,.")
    t = re.sub(r"^(to|that|about)\s+", "", t)
    t = re.sub(r"\s+(at|on|by|in|for)$", "", t)
    return t.strip()


def _when(due, now):
    if due <= now:
        return "overdue"
    mins = round((due - now).total_seconds() / 60)
    if mins < 60:
        return f"in {max(mins, 1)} minute{'s' if mins != 1 else ''}"
    t = due.strftime("%I:%M %p").lstrip("0").replace(":00", "")
    days = (due.date() - now.date()).days
    if days == 0:
        return f"today at {t}"
    if days == 1:
        return f"tomorrow at {t}"
    if days < 7:
        return f"on {due.strftime('%A')} at {t}"
    return f"on {due.strftime('%B %d').replace(' 0', ' ')} at {t}"


# ---------------------------------------------------------------- commands
def _remember(rest, now):
    due, text = parse_when(rest, now)
    task = _clean(text)
    if not task:
        return "Tell me what to remind you about, like 'remind me to stretch in 5 minutes'."
    _add(task, due)
    return f"Okay, I'll remind you to {task} {_when(due, now)}." if due else f"Added {task} to your list."


def _find(query):
    pending = [i for i in _all() if not i["done"]]
    q = query.strip()
    for i in pending:
        if q in i["text"] or i["text"] in q:
            return i
    close = difflib.get_close_matches(q, [i["text"] for i in pending], n=1, cutoff=0.5)
    return next((i for i in pending if i["text"] == close[0]), None) if close else None


def _read(now):
    pending = [i for i in _all() if not i["done"]]
    if not pending:
        return "Your list is empty."
    parts = [i["text"] + (", " + _when(dt.datetime.fromisoformat(i["due"]), now) if i["due"] else "")
             for i in pending[:5]]
    head = f"You have {len(pending)} item{'s' if len(pending) != 1 else ''}: "
    more = f"; and {len(pending) - 5} more" if len(pending) > 5 else ""
    return head + "; ".join(parts) + more + "."


def handle(text, now=None):
    """Returns a spoken reply, or None if this isn't a reminder command."""
    now = now or dt.datetime.now()
    s = re.sub(r"\s+", " ", _norm(text)).strip(" .!?,")

    m = re.match(r"^(?:remind me|remember to) (.+)$", s)
    if m and s.startswith("remember to"):
        return _remember("to " + m.group(1), now)
    m = re.match(r"^remind me (.+)$", s)
    if m:
        return _remember(m.group(1), now)
    m = (re.match(r"^(?:add|put)\s+(.+?)\s+(?:to|on|onto)\s+my\s+(?:to ?do |task |reminder )?(?:list|tasks|reminders)$", s)
         or re.match(r"^(?:add|create|new)\s+(?:a\s+)?(?:task|reminder|to ?do)[:,]?\s+(.+)$", s))
    if m:
        return _remember(m.group(1), now)
    if re.search(r"\b(what's|what is|what are|show|read|list|tell me|do i have)\b.*\b(reminders?|tasks?|to ?do|my list)\b", s):
        return _read(now)
    m = (re.match(r"^mark\s+(.+?)\s+(?:as\s+)?(?:done|complete|completed|finished)$", s)
         or re.match(r"^(?:i\s+)?(?:finished|completed|done with|check off|tick off|cross off)\s+(.+)$", s))
    if m:
        item = _find(m.group(1))
        if not item:
            return "I couldn't find that on your list."
        item["done"] = True
        _save()
        return f"Marked {item['text']} as done."
    if re.match(r"^(?:clear|remove)\s+(?:my\s+)?(?:completed|finished|done)\s+(?:tasks|reminders|items)$", s):
        _all()[:] = [i for i in _all() if not i["done"]]
        _save()
        return "Cleared your completed items."
    if re.match(r"^(?:delete|clear)\s+all\s+(?:of\s+)?(?:my\s+)?(?:reminders|tasks|to ?do list|list)$", s):
        _all().clear()
        _save()
        return "Deleted everything on your list."
    m = re.match(r"^(?:delete|cancel|remove)\s+(?:the\s+)?(?:reminder|task)\s+(.+)$", s)
    if m:
        item = _find(m.group(1))
        if not item:
            return "I couldn't find that on your list."
        _all().remove(item)
        _save()
        return f"Deleted {item['text']}."
    return None


# ---------------------------------------------------------------- called by the app loop
def check(now=None):
    """Spoken alerts for reminders that have just come due (each one fires once)."""
    now = now or dt.datetime.now()
    out = []
    for i in _all():
        if not i["done"] and i["due"] and not i["notified"] and dt.datetime.fromisoformat(i["due"]) <= now:
            i["notified"] = True
            out.append(f"Reminder: {i['text']}.")
    if out:
        _save()
    return out


def summary():
    n = sum(1 for i in _all() if not i["done"])
    return f"You have {n} unfinished item{'s' if n != 1 else ''} on your list." if n else ""
