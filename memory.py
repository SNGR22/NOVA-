"""
Memory you control. NOVA only remembers what you tell it to:
  "remember that my project is the APU assignment"   "what do you remember?"
  "forget the APU assignment"    "forget everything"
Saved in %APPDATA%\\NOVA\\memory.json. The facts are included in questions sent to your AI provider.
"""
import difflib
import json
import re

import settings

FILE = settings.DATA_DIR / "memory.json"
_facts = None


def _all():
    global _facts
    if _facts is None:
        try:
            _facts = json.loads(FILE.read_text())
        except Exception:
            _facts = []
    return _facts


def _save():
    FILE.parent.mkdir(parents=True, exist_ok=True)
    FILE.write_text(json.dumps(_all(), indent=1))


def facts():
    return [f for f in _all()][-60:]


def add(fact):
    fact = " ".join(fact.split())[:300]
    if fact and fact not in _all():
        _all().append(fact)
        _save()
    return f"Okay, I'll remember that {fact}."


def recall(query=""):
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if len(w) > 2]
    hits = [f for f in _all() if any(w in f.lower() for w in words)] if words else list(_all())
    if not hits:
        return "I don't have anything saved about that yet. Say 'remember that' followed by what you want me to keep."
    shown = "; ".join(hits[-5:])
    return f"Here's what I remember: {shown}."


def forget(query):
    close = difflib.get_close_matches(query.lower(), [f.lower() for f in _all()], n=1, cutoff=0.4)
    hit = next((f for f in _all() if query.lower() in f.lower() or (close and f.lower() == close[0])), None)
    if not hit:
        return "I couldn't find that in my memory."
    _all().remove(hit)
    _save()
    return f"Forgotten: {hit}."


def handle(text):
    s = " ".join(text.strip().split()).strip(" .!?,")
    if re.match(r"^forget (everything|all)$|^(clear|wipe|erase) (my |your )?memory$", s, re.I):
        _all().clear()
        _save()
        return "I've forgotten everything."
    m = re.match(r"^(?:please )?remember (?:that )?(?!to\b)(.+)$", s, re.I)
    if m:
        return add(m.group(1))
    if re.match(r"^what (?:do you|did i ask you to) (?:remember|know)(?: about me)?$|^(?:show|read|list) (?:me )?(?:my |your )?(?:memory|memories|saved facts)$", s, re.I):
        return recall()
    if re.search(r"what (?:was|is) (?:the |my )?(?:last |current )?project (?:i was|i'm|i am) working on", s, re.I):
        return recall("project")
    m = re.match(r"^forget (?:that |about )?(.+)$", s, re.I)
    if m:
        return forget(m.group(1))
    return None
