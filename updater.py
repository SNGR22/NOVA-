"""
Checks GitHub Releases for a newer NOVA. This only CHECKS and tells you about it; downloading and
installing updates comes with the verified-download stage, so nothing here pretends to update anything.
"""
import re

import requests

import settings
from version import VERSION

DEFAULT_REPO = "SNGR22/NOVA-"


def parse(tag):
    """'v1.2.3' -> (1, 2, 3); anything that isn't a version number -> None."""
    m = re.fullmatch(r"v?(\d+)\.(\d+)(?:\.(\d+))?", tag.strip())
    return tuple(int(x or 0) for x in m.groups()) if m else None


def check(repo=None, include_prereleases=True):
    """Returns {"version", "tag", "notes", "url"} for a newer release, or None. Raises on network errors."""
    cfg = settings.load()
    repo = repo or cfg.get("update_repo") or DEFAULT_REPO
    r = requests.get(f"https://api.github.com/repos/{repo}/releases?per_page=15",
                     headers={"Accept": "application/vnd.github+json"}, timeout=10)
    r.raise_for_status()
    best = None
    for rel in r.json():
        v = parse(rel.get("tag_name", ""))
        if not v or rel.get("draft") or (rel.get("prerelease") and not include_prereleases):
            continue
        if not best or v > best[0]:
            best = (v, rel)
    if best and best[0] > parse(VERSION):
        v, rel = best
        notes = (rel.get("body") or "").strip().splitlines()
        return {"version": ".".join(map(str, v)), "tag": rel["tag_name"], "url": rel["html_url"],
                "notes": notes[0][:120] if notes else "Enhancements and bug fixes"}
    return None
