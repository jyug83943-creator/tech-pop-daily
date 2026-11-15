"""Recurring cast for Tech Pop Tales: characters come back across episodes with the same look, voice and catchphrase.

data/cast.json holds every character a generated story introduced. The writers' room is offered a few regulars
(least-recently used first), and any character whose name matches a regular is forced back to the stored look and
voice, so a returning favourite is recognisable at thumbnail size and by ear.
"""
import json

from .common import ROOT

BOOK = ROOT / "data" / "cast.json"
LOOK_KEYS = ("species", "color", "voice", "speed", "pitch", "outfit")
TRAIT_KEYS = ("catchphrase", "quirk", "voice_style", "want", "flaw")


def load(path=None):
    p = path or BOOK
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save(book, path=None):
    p = path or BOOK
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(book, indent=2, ensure_ascii=False), encoding="utf-8")


def regulars(book, count=3):
    """Characters to offer the writers' room: fewest episodes first, then least recent."""
    rows = sorted(book.values(), key=lambda c: (len(c.get("episodes", [])), c.get("last", "")))
    return rows[:count]


def brief(rows):
    """Prompt text describing returning characters."""
    if not rows:
        return ""
    lines = []
    for c in rows:
        bits = [f"catchphrase \"{c['catchphrase']}\"" if c.get("catchphrase") else "",
                f"quirk: {c['quirk']}" if c.get("quirk") else "", f"talks: {c['voice_style']}" if c.get("voice_style") else ""]
        lines.append(f"- {c['name']} ({c.get('species', 'human')})" + (": " + "; ".join(b for b in bits if b) if any(bits) else ""))
    return ("\n\nRETURNING CAST. Fans know these characters. Bring back one or two of them when they fit the lesson, "
            "with the same name, species, catchphrase and personality (they may have grown since last time). "
            "New characters are welcome alongside them.\n" + "\n".join(lines))


def apply(story, book):
    """Force any returning character back to the stored look and voice. Returns the names that returned."""
    back = []
    for c in story.get("cast", {}).values():
        known = book.get(c.get("name", "").strip().lower())
        if known:
            for k in LOOK_KEYS:
                if k in known:
                    c[k] = json.loads(json.dumps(known[k]))
            back.append(known["name"])
    return back


def remember(story, bible, book, date):
    """Add or refresh every character of a story in the book."""
    traits = {t.get("name", "").strip().lower(): t for t in (bible or {}).get("characters", [])}
    for c in story.get("cast", {}).values():
        key = c.get("name", "").strip().lower()
        if not key:
            continue
        row = book.setdefault(key, {"name": c["name"], "episodes": []})
        if not row.get("species"):  # first appearance fixes the look
            row.update({k: c[k] for k in LOOK_KEYS if k in c})
        for k in TRAIT_KEYS:
            if traits.get(key, {}).get(k) and not row.get(k):
                row[k] = traits[key][k]
        if story["name"] not in row["episodes"]:
            row["episodes"].append(story["name"])
        row["last"] = date
    return book
