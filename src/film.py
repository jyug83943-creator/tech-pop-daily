"""Tech Pop Tales: fully animated cartoon story films with a lesson at the end.

python -m src.film assets/stories/clocktower-bo.json            # voice + animate + mix -> out/*.mp4
python -m src.film assets/stories/clocktower-bo.json --stills   # contact sheet of key moments only
python -m src.film --generate "why asking for help is a strength"   # new story via Gemini -> data/stories/
python -m src.film --list
python -m src.film assets/stories/clocktower-bo.json --look flat  # the older flat 2D look

A story file is original fiction: a cast (outfit + voice per character), scenes (background, time of
day, weather, who stands where) and beats (one spoken line each, with emotion, emote and camera shot).
The film is title card -> acts -> "THE MORAL". Nothing is published from here; the command writes the
MP4, a cover still, a contact sheet and a metadata JSON for review.

Looks: "world" (default) is the cartoon kit's inked 3D world (assets/cartoon-kit/film3d: three.js sets, toon
materials, ink + lens + grade passes, beat-driven camera); "flat" is the painted 2D stage (assets/cartoon-kit/film).
Both share staging, acting, captions and cards through film/stage.js. "explainer" is the flat stage under a
muted warm grade with a narrated, data-backed layer (film/explainer.js): place/date cards, era badges, a
SPECULATION tag, myth-check verdict stamps, big-number cards and question/answer cards. Stories with
`"format": "explainer"` pick it by default; they are narrator-only, cite `sources` and end on THE ANSWER.
See docs/plainpaisa-direction.md for the storytelling recipe.
"""
import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from . import cartoon, film_cast, film_teasers, music, render, tts
from .common import ASSETS, FONTS, OUT, ROOT, load_config, load_history, log, run, save_history, slugify

FPS = 30
KIT = ASSETS / "cartoon-kit"
ENGINE_FILES = ("index.html", "main.js", "critters.js", "props.js", "stage.js", "explainer.js")
LOOKS = ("world", "flat", "explainer", "sketch")
WIDE_LOOKS = ("sketch",)  # 16:9 looks; every other look renders a vertical 1080x1920 frame
DEFAULT_LOOK = "world"
# explainer format (narrated, source-backed what-if / myth-check stories in the PlainPaisa-inspired style)
TAGS = ("SPECULATION", "THOUGHT EXPERIMENT", "ESTIMATE", "DEBATED")
VERDICTS = ("TRUE", "MOSTLY TRUE", "HALF TRUE", "MOSTLY FALSE", "FALSE")
EXPLAINER_SERIES = "TECH POP EXPLAINS"
EXPLAINER_CTA = "TELL US IN THE COMMENTS"
EXPLAINER_NOTE = ("Education only. Facts come from the sources below; estimates and speculation are labelled on screen. "
                  "Real people are shown as illustrations and are not quoted.")


def is_explainer(story):
    return story.get("format") == "explainer"


def look_for(story, asked=None):
    """The look to render: the one asked for on the command line, else the story's own, else by format."""
    return asked or story.get("look") or ("explainer" if is_explainer(story) else DEFAULT_LOOK)


def frame_size(look=DEFAULT_LOOK):
    """(width, height) of a rendered frame: 1920x1080 for the wide sketch look, 1080x1920 for the rest."""
    return (1920, 1080) if look in WIDE_LOOKS else (1080, 1920)


def wants_teasers(story, look=DEFAULT_LOOK):
    """Vertical teaser Shorts are cut straight from a long vertical episode, never from a 16:9 film."""
    return story.get("length") == "long" and look not in WIDE_LOOKS


def engine_sources(look=DEFAULT_LOOK):
    """(source path, name in the web folder) for every file the chosen look renders with."""
    if look not in LOOKS:
        raise ValueError(f"look must be one of {', '.join(LOOKS)}")
    own = KIT / ("film3d" if look == "world" else "film")
    if look == "sketch":
        files = [(own / "sketch.html", "index.html"), (own / "sketch.js", "main.js"), (own / "boards.js", "boards.js")]
    else:
        files = [(own / "index.html", "index.html"), (own / "main.js", "main.js")]
    files += [(KIT / "film" / n, n) for n in ENGINE_FILES if n not in ("index.html", "main.js")]
    files.append((KIT / "engine/motion.js", "motion.js"))
    if look == "world":
        files += [(KIT / "engine/paint.js", "paint.js"), (KIT / "runtime/lib/three.module.js", "lib/three.module.js")]
    return files
STORIES = ASSETS / "stories"
GENERATED = ROOT / "data" / "stories"
EXPLAINERS = ASSETS / "explainers"  # loaded by name, kept out of --next/--all so the weekly tale job never posts them
EMOTIONS = ("neutral", "happy", "proud", "sad", "worried", "angry", "surprised", "laugh",
            "thinking", "excited", "scared", "relieved")
SLOTS = ("farleft", "left", "center", "right", "farright")
BACKGROUNDS = ("meadow", "forest", "town", "workshop", "desert", "shore", "mountain", "space", "castle", "library", "farm", "underwater")
TIMES = ("day", "dawn", "sunset", "night", "storm")
WEATHER = ("none", "rain", "snow", "fireflies", "leaves", "sparkles", "lightning", "bubbles", "petals", "shooting_stars")
EMOTES = ("!", "?", "idea", "heart", "sweat", "anger", "zzz", "star", "sad", "music", "sparkle")
SHOTS = ("wide", "mid", "close")
POSES = ("hang", "hip", "wave", "up", "point", "thumb", "temple", "cheek", "belly", "cross", "shield", "lift", "reach")
SPECIES = ("human", "cat", "fox", "bear", "rabbit", "dog", "mouse", "owl", "robot", "pig", "panda", "frog")
PROPS = ("clock", "lantern", "chest", "bread", "books", "campfire", "signpost", "table", "gift", "computer",
         "phone", "bench", "rock", "flowerpot", "coins", "lamp", "tree", "crate", "robotarm", "cake",
         "rocket", "telescope", "globe", "shield", "banner", "balloon", "fence", "mailbox", "guitar", "trophy")
TRANSITIONS = ("fade", "iris", "wipe", "slide", "curtain", "diamond")
VOICES = ("am_puck", "am_eric", "am_adam", "am_michael", "am_fenrir", "am_liam", "am_echo", "am_onyx", "bm_george",
          "bm_lewis", "bm_daniel", "bm_fable", "af_heart", "af_bella", "af_nicole", "af_sarah", "af_sky", "af_nova",
          "af_river", "bf_emma", "bf_isabella", "bf_alice", "bf_lily")
SERIES = "TECH POP TALES"
MAX_SECONDS = 175  # YouTube Shorts allows up to 3 minutes; --long lifts this for regular uploads
FREEZE_SECONDS = 1.0  # serial parts hold the cliffhanger frame this long before the end card
CTA = "FOLLOW FOR MORE TALES"
DISCLOSURE = "Original story. Narration and animation are AI-generated."


# ───────────────────────── story files ─────────────────────────
def moves_of(beat):
    """A beat's moves as {character: slot or "off"}; story files may use a dict or a list of {id, to}."""
    m = beat.get("move") or {}
    return {x["id"]: x["to"] for x in m} if isinstance(m, list) else dict(m)


def blocking(story):
    """Positions per beat: [[(at, to), ...] per scene]. New arrivals walk in during a scene's first beat;
    `"enter": "later"` keeps a character off stage until a beat moves them on."""
    out, previous = [], set()
    for n, s in enumerate(story["scenes"]):
        current = {x["id"]: "off" if x.get("enter") == "later" else x["slot"] for x in s["stage"]}
        arriving = {x["id"] for x in s["stage"] if n and x["id"] not in previous and x.get("enter") != "later"}
        rows = []
        for j, b in enumerate(s["beats"]):
            at = dict(current)
            if j == 0:
                at.update({cid: "off" for cid in arriving})
            to = dict(current)
            to.update(moves_of(b))
            rows.append((at, to))
            current = to
        out.append(rows)
        previous = {cid for cid, slot in current.items() if slot != "off"}
    return out


# sketch boards: one hand-drawn diagram per scene; (min items, max items) per type
BOARDS = {"flow": (2, 5), "compare": (2, 2), "timeline": (2, 6), "table": (1, 8), "bars": (2, 10), "lineup": (11, 12)}
BOARD_TEXT = 28  # characters for a label, date, role, point or cell
LANGS = ("en", "hi")


def _text_ok(value, limit):
    return isinstance(value, str) and 0 < len(value) <= limit


def _board_errors(board, where):
    """Problems with a scene's sketch board, each prefixed with `where` (e.g. "scene 2")."""
    kind = board.get("type") if isinstance(board, dict) else None
    if kind not in BOARDS:
        return [f"{where}: board type must be one of {', '.join(BOARDS)}"]
    errors, items = [], board.get("items")
    if not _text_ok(board.get("title"), 50):
        errors.append(f"{where}: board title must be text of at most 50 characters")
    lo, hi = BOARDS[kind]
    if not isinstance(items, list) or not lo <= len(items) <= hi:
        return errors + [f"{where}: board {kind} needs {lo}-{hi} items" if lo != hi else f"{where}: board {kind} needs {lo} items"]
    if kind in ("table", "bars") and not _text_ok(board.get("as_of"), 24):
        errors.append(f"{where}: board {kind} needs as_of (the date the numbers were read)")
    columns = board.get("columns") or []
    if kind == "table" and not (2 <= len(columns) <= 4 and all(_text_ok(c, BOARD_TEXT) for c in columns)):
        errors.append(f"{where}: board table needs 2-4 columns of at most {BOARD_TEXT} characters")
    fields = {"flow": ("label",), "compare": ("label",), "timeline": ("when", "label"), "bars": ("label",), "lineup": ("label",)}
    for n, item in enumerate(items, 1):
        tag = f"{where}: board item {n}"
        if not isinstance(item, dict):
            errors.append(f"{tag} must be an object")
            continue
        for field in fields.get(kind, ()):
            if not _text_ok(item.get(field), BOARD_TEXT):
                errors.append(f"{tag} {field} must be text of at most {BOARD_TEXT} characters")
        if item.get("role") is not None and not _text_ok(item["role"], BOARD_TEXT):
            errors.append(f"{tag} role must be text of at most {BOARD_TEXT} characters")
        if kind == "compare":
            points = item.get("points") or []
            if not (isinstance(points, list) and len(points) <= 3 and all(_text_ok(x, BOARD_TEXT) for x in points)):
                errors.append(f"{tag} needs up to 3 points of at most {BOARD_TEXT} characters")
        if kind == "bars" and (isinstance(item.get("value"), bool) or not isinstance(item.get("value"), (int, float)) or item["value"] < 0):
            errors.append(f"{tag} value must be a number of at least 0")
        if kind == "table":
            cells = item.get("cells") or []
            if len(cells) != len(columns):
                errors.append(f"{tag} needs {len(columns)} cells")
            elif not all(_text_ok(c, BOARD_TEXT) for c in cells):
                errors.append(f"{tag} cells must be text of at most {BOARD_TEXT} characters")
    return errors


def _board_times(board, beats, a, b):
    """One frame per board item, when its stroke starts drawing. A beat's `show` (items visible by the end of that
    beat) spreads the newly shown items over the beat; items after the last `show` spread over the rest of the
    scene. Without any `show` the items spread evenly over the whole scene."""
    n, lead = len(board["items"]), 10

    def spread(count, start, end):
        start = min(start, b - 1)
        end = max(start + 1, min(end, b))
        return [min(b - 1, start + round((end - start) * j / count)) for j in range(count)]

    times, shown, after = [], 0, a + lead
    for beat in beats:
        want = min(n, beat.get("show") or 0)
        if want > shown:
            times += spread(want - shown, beat["a"] + (lead if beat["a"] == a else 0), beat["b"] - lead)
            shown, after = want, beat["b"]
    if shown < n:
        times += spread(n - shown, after, b - lead)
    return times


def validate(story):
    """Raise ValueError with every problem found, so a bad story is fixed in one pass."""
    errors = []
    for key in ("title", "logline", "moral", "cast", "scenes"):
        if not story.get(key):
            errors.append(f"missing {key}")
    cast = story.get("cast") or {}
    for cid, c in cast.items():
        species = c.get("species", "human")
        if species not in SPECIES:
            errors.append(f"cast {cid}: species must be one of {', '.join(SPECIES)}")
        if not isinstance(c.get("outfit", {}), dict) or (species == "human" and "tunic" not in (c.get("outfit") or {})):
            errors.append(f"cast {cid}: a human outfit needs a tunic colour")
        if not c.get("name") or not c.get("voice") or not re.fullmatch(r"#[0-9a-fA-F]{6}", c.get("color", "")):
            errors.append(f"cast {cid}: needs name, voice and a #rrggbb colour")
    scenes = story.get("scenes") or []
    if len(scenes) < 3:
        errors.append("a story needs at least 3 scenes (setup, trouble, resolution)")
    if story.get("look") not in (None, *LOOKS):
        errors.append(f"look must be one of {', '.join(LOOKS)}")
    if story.get("lang") not in (None, *LANGS):
        errors.append(f"lang must be one of {', '.join(LANGS)}")
    if story.get("host") is not None and story["host"] not in cast:
        errors.append("host must be a cast member")
    sketch = story.get("look") == "sketch"
    if is_explainer(story):
        sources = story.get("sources") or []
        if not sources or any(not str(x.get("url", "")).startswith("http") or not x.get("title") for x in sources):
            errors.append("an explainer needs sources, each with a title and an http(s) url")
        if any(b.get("who") != "narrator" for s in scenes for b in s.get("beats") or []):
            errors.append("an explainer is narrator-only: real people appear as illustrations and are never quoted")
    for i, s in enumerate(scenes):
        where = f"scene {i + 1}"
        if s.get("tag") not in (None, *TAGS):
            errors.append(f"{where}: tag must be one of {', '.join(TAGS)}")
        for field, limit in (("place", 40), ("era", 10), ("era_sub", 24)):
            if s.get(field) is not None and not (isinstance(s[field], str) and 0 < len(s[field]) <= limit):
                errors.append(f"{where}: {field} must be text of at most {limit} characters")
        for field, allowed in (("bg", BACKGROUNDS), ("time", TIMES), ("weather", WEATHER), ("transition", TRANSITIONS)):
            if field in s and s[field] not in allowed:
                errors.append(f"{where}: {field} must be one of {', '.join(allowed)}")
        if s.get("bg") is None and not sketch:  # the sketch look draws paper, not a set
            errors.append(f"{where}: needs a bg")
        if s.get("board") is not None:
            errors += _board_errors(s["board"], where)
        shown, top = 0, len((s.get("board") or {}).get("items") or [])
        for j, b in enumerate(s.get("beats") or []):
            if b.get("show") is None:
                continue
            if not (isinstance(b["show"], int) and not isinstance(b["show"], bool) and shown <= b["show"] <= top and b["show"] >= 1):
                errors.append(f"{where} beat {j + 1}: show must be 1-{top} and never go down")
            else:
                shown = b["show"]
        stage = s.get("stage") or []
        if not stage:
            errors.append(f"{where}: needs a stage")
        slots = [x.get("slot") for x in stage]
        if len(set(slots)) != len(slots) or any(x not in SLOTS for x in slots):
            errors.append(f"{where}: stage slots must be unique and one of {', '.join(SLOTS)}")
        for x in stage:
            if x.get("id") not in cast:
                errors.append(f"{where}: unknown character {x.get('id')}")
        for p in s.get("props") or []:
            if p.get("kind") not in PROPS:
                errors.append(f"{where}: prop must be one of {', '.join(PROPS)}")
            x = p.get("x", "center")
            if not (x in SLOTS or (isinstance(x, (int, float)) and -100 <= x <= 1180)):
                errors.append(f"{where}: prop x must be a slot or a number of pixels")
            if p.get("layer", "back") not in ("back", "front"):
                errors.append(f"{where}: prop layer must be back or front")
        on = {x.get("id") for x in stage}
        if not s.get("beats"):
            errors.append(f"{where}: needs beats")
        for j, b in enumerate(s.get("beats") or []):
            tag = f"{where} beat {j + 1}"
            if b.get("who") != "narrator" and b.get("who") not in on:
                errors.append(f"{tag}: speaker must be the narrator or on stage")
            if not 3 <= len((b.get("text") or "").split()) <= 40:
                errors.append(f"{tag}: line must be 3-40 words")
            for field, allowed in (("emotion", EMOTIONS), ("emote", EMOTES), ("shot", SHOTS), ("pose", POSES)):
                if b.get(field) not in (None, *allowed):
                    errors.append(f"{tag}: {field} must be one of {', '.join(allowed)}")
            for cid, mood in (b.get("react") or {}).items():
                if cid not in on or mood not in EMOTIONS:
                    errors.append(f"{tag}: bad reaction {cid}={mood}")
            if b.get("verdict") not in (None, *VERDICTS):
                errors.append(f"{tag}: verdict must be one of {', '.join(VERDICTS)}")
            stat = b.get("stat")
            if stat is not None and not (isinstance(stat, dict) and isinstance(stat.get("value"), str)
                                         and 0 < len(stat["value"]) <= 10 and len(stat.get("label", "")) <= 40):
                errors.append(f"{tag}: stat must be {{value: up to 10 characters, label: up to 40}}")
            try:
                for cid, target in moves_of(b).items():
                    if cid not in on or target not in (*SLOTS, "off"):
                        errors.append(f"{tag}: bad move {cid}->{target}")
            except (KeyError, TypeError):
                errors.append(f"{tag}: move must be {{id: slot}} or [{{id, to}}]")
    if not errors:
        for i, rows in enumerate(blocking(story)):
            for j, (_, to) in enumerate(rows):
                taken = [v for v in to.values() if v != "off"]
                if len(taken) != len(set(taken)):
                    errors.append(f"scene {i + 1} beat {j + 1}: two characters would share a slot")
                who = story["scenes"][i]["beats"][j]["who"]
                if who != "narrator" and to.get(who) == "off":
                    errors.append(f"scene {i + 1} beat {j + 1}: {who} speaks while off stage")
    if errors:
        raise ValueError("Story is not valid:\n - " + "\n - ".join(errors))
    return story


def repair(story):
    """Fix the slips a language model makes (unknown enum values, duplicate slots, speakers missing from the
    stage) so validation only rejects real story problems."""
    story = json.loads(json.dumps(story))
    used_voices = set()
    for cid, c in story.get("cast", {}).items():
        c["species"] = c.get("species", "human") if c.get("species", "human") in SPECIES else "human"
        c.setdefault("outfit", {})
        if c["species"] == "human":
            c["outfit"].setdefault("tunic", "#4f7fb8")
            c["outfit"].setdefault("skin", "#f5c9a0")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", c.get("color", "")):
            c["color"] = "#ffcf5a"
        if c.get("voice") not in VOICES or c["voice"] in used_voices:
            c["voice"] = next(v for v in VOICES if v not in used_voices and v != "bm_fable")
        used_voices.add(c["voice"])
        c["speed"] = min(1.2, max(.85, float(c.get("speed", 1.0) or 1.0)))
        c["pitch"] = min(4.0, max(-4.0, float(c.get("pitch", 0) or 0)))
    story.setdefault("narrator", {"voice": "bm_fable", "speed": .98, "pitch": -1})
    for n, s in enumerate(story.get("scenes", [])):
        for field, allowed, default in (("bg", BACKGROUNDS, "meadow"), ("time", TIMES, "day"), ("weather", WEATHER, "none"),
                                        ("transition", TRANSITIONS, TRANSITIONS[n % len(TRANSITIONS)])):
            if s.get(field) not in allowed:
                s[field] = default
        seen, stage = set(), []
        for x in s.get("stage", []):
            if x.get("id") in story.get("cast", {}) and x["id"] not in {y["id"] for y in stage}:
                if x.get("slot") not in SLOTS or x["slot"] in seen:
                    x["slot"] = next(sl for sl in ("left", "right", "center", "farleft", "farright") if sl not in seen)
                seen.add(x["slot"])
                stage.append(x)
        s["stage"] = stage
        s["props"] = [p for p in s.get("props", []) if p.get("kind") in PROPS]
        for p in s["props"]:
            if p.get("x") not in SLOTS and not isinstance(p.get("x"), (int, float)):
                p["x"] = "center"
            if p.get("layer") not in ("back", "front"):
                p["layer"] = "back"
        for b in s.get("beats", []):
            who = b.get("who")
            if who != "narrator" and who in story.get("cast", {}) and who not in {x["id"] for x in stage}:
                free = next((sl for sl in ("left", "right", "center", "farleft", "farright") if sl not in seen), None)
                if free:
                    stage.append({"id": who, "slot": free})
                    seen.add(free)
            elif who not in story.get("cast", {}):
                b["who"] = "narrator"
            if b.get("emotion") not in EMOTIONS:
                b["emotion"] = "neutral"
            for field, allowed in (("emote", EMOTES), ("shot", SHOTS), ("pose", POSES)):
                if b.get(field) not in allowed:
                    b.pop(field, None)
            on = {x["id"] for x in stage}
            b["react"] = {k: v for k, v in (b.get("react") or {}).items() if k in on and v in EMOTIONS}
            if not b["react"]:
                b.pop("react")
            try:
                mv = {k: v for k, v in moves_of(b).items() if k in on and v in (*SLOTS, "off")}
            except (KeyError, TypeError):
                mv = {}
            if mv:
                b["move"] = mv
            else:
                b.pop("move", None)
    return story


def load_story(path):
    path = Path(path)
    if not path.exists():
        for folder in (STORIES, GENERATED, EXPLAINERS):
            if (folder / f"{path.stem}.json").exists():
                path = folder / f"{path.stem}.json"
                break
    story = json.loads(path.read_text(encoding="utf-8"))
    story.setdefault("name", slugify(story.get("title", path.stem)))
    return validate(story)


def list_stories():
    found = []
    for folder in (STORIES, GENERATED):
        for p in sorted(folder.glob("*.json")) if folder.exists() else []:
            s = json.loads(p.read_text(encoding="utf-8"))
            found.append((p, s))
    return found


STORY_SCHEMA = {
    "type": "OBJECT",
    "required": ["name", "title", "logline", "moral", "theme", "cast", "narrator", "scenes"],
    "properties": {
        "name": {"type": "STRING"}, "title": {"type": "STRING"}, "logline": {"type": "STRING"},
        "moral": {"type": "STRING"}, "theme": {"type": "STRING"},
        "cast": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["id", "name", "species", "color", "voice", "outfit"], "properties": {
            "id": {"type": "STRING"}, "name": {"type": "STRING"}, "species": {"type": "STRING"}, "color": {"type": "STRING"},
            "voice": {"type": "STRING"}, "speed": {"type": "NUMBER"}, "pitch": {"type": "NUMBER"},
            "outfit": {"type": "OBJECT", "properties": {
                "tunic": {"type": "STRING"}, "skin": {"type": "STRING"}, "hair": {"type": "STRING"}, "cap": {"type": "STRING"},
                "dress": {"type": "STRING"}, "apron": {"type": "STRING"}, "beard": {"type": "STRING"}, "brows": {"type": "STRING"},
                "moustache": {"type": "STRING"}, "toga": {"type": "STRING"}, "stout": {"type": "BOOLEAN"},
                "fur": {"type": "STRING"}, "belly": {"type": "STRING"}, "scarf": {"type": "STRING"}, "hat": {"type": "STRING"},
                "glasses": {"type": "BOOLEAN"}}}}}},
        "narrator": {"type": "OBJECT", "properties": {"voice": {"type": "STRING"}, "speed": {"type": "NUMBER"}, "pitch": {"type": "NUMBER"}}},
        "scenes": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["label", "bg", "time", "weather", "stage", "beats"], "properties": {
            "label": {"type": "STRING"}, "bg": {"type": "STRING"}, "time": {"type": "STRING"}, "weather": {"type": "STRING"},
            "transition": {"type": "STRING"},
            "props": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["kind", "x"], "properties": {
                "kind": {"type": "STRING"}, "x": {"type": "STRING"}, "layer": {"type": "STRING"}, "label": {"type": "STRING"}}}},
            "stage": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["id", "slot"], "properties": {
                "id": {"type": "STRING"}, "slot": {"type": "STRING"}, "enter": {"type": "STRING"}, "exit": {"type": "BOOLEAN"}}}},
            "beats": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["who", "text", "emotion"], "properties": {
                "who": {"type": "STRING"}, "text": {"type": "STRING"}, "emotion": {"type": "STRING"}, "emote": {"type": "STRING"},
                "shot": {"type": "STRING"}, "pose": {"type": "STRING"},
                "react": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["id", "emotion"], "properties": {
                    "id": {"type": "STRING"}, "emotion": {"type": "STRING"}}}},
                "move": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["id", "to"], "properties": {
                    "id": {"type": "STRING"}, "to": {"type": "STRING"}}}}}}}}}},
    },
}

LENGTHS = {
    # spoken seconds, scenes, beats in total, beats per scene
    "short": {"seconds": "80-120", "scenes": "4 or 5", "beats": "16-24", "per_scene": "3-6"},
    "long": {"seconds": "240-360 (a 4-6 minute episode)", "scenes": "7 to 10", "beats": "50-75", "per_scene": "5-9"},
}

CRAFT = """Craft (this is what separates a great cartoon from a filler one):
- CHARACTERS. Each one has a WANT, a FLAW that blocks it, a QUIRK you can see or hear, and a CATCHPHRASE that comes back at
  least twice and lands differently the last time. Give every character a different way of talking (one grand and wordy,
  one blunt, one asks questions, one counts everything...). Pair opposites: a schemer with a worrier, a show-off with a realist.
- NARRATOR. A personality, not a reader of captions: warm, dry and a little cheeky, like a storyteller who has seen it all.
  The narrator may comment on a character's choice, gets contradicted by a character at least once ("I did NOT run." "He ran."),
  and lands the final line before the moral. Narrator lines are short and rhythmic; dialogue carries the scenes.
- HUMOR. At least 4 specific jokes in a short film, 10 or more in a long one, using different tools: rule of three (two normal,
  third absurd), a running gag that pays off at the climax, a callback to an early line, deadpan understatement, a character
  saying the confident wrong thing right before it goes wrong, and visual gags with emotes and moves. No mean jokes, no toilet humor.
- STORY. Open on a funny or intriguing first line (hook first, not a plain "once upon a time"). Plant a detail early that
  saves the day later. The flaw must cause the trouble, the trouble must escalate twice, the low point must cost something,
  and the hero must choose to change (not get rescued). The lesson is shown in action, never preached before the end.
- HEART. One quiet, sincere beat near the end so the moral feels earned."""

LONG_EXTRA = """Long-episode structure (scenes in order, labels in capitals): THE HOOK, ONCE UPON A TIME, THE PLAN, FIRST TROUBLE,
IT GETS WORSE, THE TWIST, ROCK BOTTOM, THE CHANGE, THE FIX, HAPPILY EVER AFTER (merge or drop scenes to fit 7-10).
Give a side character a B-plot (a small goal of their own) that crosses the main story at THE TWIST.
Vary backgrounds, times of day and weather across scenes so the episode travels."""


def format_rules(n, max_cast):
    """The cast, stage and beat rules every generated film story follows (enums come from the renderer).
    `n` holds the scene/beat counts (see LENGTHS); `max_cast` caps the number of characters."""
    return f"""- 2 to {max_cast} characters. species is one of {', '.join(SPECIES)}. Mixing people, animals and a robot is welcome.
  Give each a short id (lowercase), name, a distinct #rrggbb caption colour and an outfit object.
  People: tunic and skin colours, optional hair, cap, dress, apron, beard, brows, moustache, toga, stout.
  Animals and robots: optional fur, belly, tunic (a vest colour), scarf, hat, glasses.
  Kokoro voice from: {' '.join(v for v in VOICES if v != 'bm_fable')}. No two characters share a voice; pitch -3..3 makes small
  characters higher and big ones deeper. Narrator voice: bm_fable.
- {n['scenes']} scenes, {n['per_scene']} beats per scene, {n['beats']} beats in total. Each line is 4-30 words, plain spoken
  English, no stage directions, no emoji.
- Mix narrator lines with dialogue (about 1 narrator line to 3 character lines). Characters in a beat must be on that
  scene's stage. Use slots {', '.join(SLOTS)}, unique per scene.
- Use movement: a beat may move characters ([{{"id","to"}}] where to is a slot or "off"). A stage entry with enter "later" starts off
  stage and needs a move to walk on; exit true walks them off at the end of the scene.
- Listeners react: a beat may list react entries ({{"id","emotion"}} for on-stage characters who are not speaking), so the
  straight man looks worried while the clown is excited.
- Dress each scene with 0-3 props from: {', '.join(PROPS)}. x is a slot name; layer back or front; a signpost may have a short label.
- bg is one of {', '.join(BACKGROUNDS)}; time one of {', '.join(TIMES)}; weather one of {', '.join(WEATHER)}; transition one of {', '.join(TRANSITIONS)}.
- emotion one of {', '.join(EMOTIONS)}; optional emote one of {', '.join(EMOTES)}; optional shot one of {', '.join(SHOTS)};
  optional pose one of {', '.join(POSES)}. Use close shots on punchlines and wide shots on chaos."""


def story_brief(length="short"):
    n = LENGTHS[length]
    structure = (LONG_EXTRA if length == "long" else
                 "Structure: scenes labelled ONCE UPON A TIME, THE TROUBLE, THE TWIST, and a resolution scene "
                 "(HAPPILY EVER AFTER, THE FIX or THE LESSON).")
    return f"""Write an ORIGINAL animated cartoon story for a vertical film (about {n['seconds']} seconds spoken).
It must teach one clear lesson, shown through what happens, never lectured at the start.
{structure}
{CRAFT}
Rules:
{format_rules(n, 5 if length == 'long' else 4)}
- Moral: one sentence under 14 words that a child could repeat.
- Title under 6 words. Logline under 10 words and curiosity-first.
- Do not retell a real person's life or invent facts about real events. Fiction only, nothing frightening beyond mild peril."""


STORY_BRIEF = story_brief("short")

BIBLE_SCHEMA = {
    "type": "OBJECT",
    "required": ["premise", "characters", "narrator_persona", "running_gag", "setups_and_payoffs", "jokes", "beat_outline"],
    "properties": {
        "premise": {"type": "STRING"},
        "characters": {"type": "ARRAY", "items": {
            "type": "OBJECT", "required": ["name", "species", "want", "flaw", "quirk", "catchphrase", "voice_style"],
            "properties": {k: {"type": "STRING"} for k in ("name", "species", "want", "flaw", "quirk", "catchphrase", "voice_style", "arc")}}},
        "narrator_persona": {"type": "STRING"},
        "running_gag": {"type": "STRING"},
        "setups_and_payoffs": {"type": "ARRAY", "items": {"type": "STRING"}},
        "jokes": {"type": "ARRAY", "items": {"type": "STRING"}},
        "beat_outline": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
}

CRITIC_SCORES = ("hook", "characters", "humor", "narrator", "stakes", "payoff")
CRITIC_SCHEMA = {
    "type": "OBJECT",
    "required": [*CRITIC_SCORES, "notes"],
    "properties": {**{k: {"type": "INTEGER"} for k in CRITIC_SCORES}, "notes": {"type": "ARRAY", "items": {"type": "STRING"}}},
}
CRITIC_PASS = 8  # every score must reach this, or the script gets one punch-up rewrite


def bible_prompt(idea, length):
    return (f"You run the writers' room for a cartoon series of original moral fables.\n{CRAFT}\n\n"
            f"Plan a {'4-6 minute episode' if length == 'long' else '90 second short'} about: {idea}\n"
            f"Species available: {', '.join(SPECIES)}. Return the story bible: premise, 2-{5 if length == 'long' else 4} "
            "characters (want, flaw, quirk, catchphrase, voice_style, arc), the narrator's persona, one running gag, "
            "the setups and their payoffs, the jokes written out word for word, and a scene-by-scene beat outline.")


def critic_prompt(story):
    return ("You are a tough head writer at an animation studio. Score this cartoon script 1-10 on: hook (first two lines), "
            "characters (distinct voices, catchphrases paid off, real change), humor (specific, varied, funny out loud), "
            "narrator (personality, interplay with the cast), stakes (escalation, cost), payoff (setups paid, earned moral). "
            "Then give at most 8 concrete notes, each naming the scene and beat and the exact fix or replacement line.\n\n"
            + json.dumps(story, ensure_ascii=False)[:40000])


def _from_model(data):
    data = dict(data)
    cast = data.get("cast") or []
    data["cast"] = {c.pop("id"): c for c in cast} if isinstance(cast, list) else cast
    data["name"] = slugify(data.get("name") or data.get("title", "story"))
    for s in data.get("scenes", []):
        for p in s.get("props", []):
            if isinstance(p.get("x"), str) and p["x"].lstrip("-").isdigit():
                p["x"] = int(p["x"])
        for x in s.get("stage", []):
            if x.get("enter") not in ("later",):
                x.pop("enter", None)
            if not x.get("exit"):
                x.pop("exit", None)
        for b in s.get("beats", []):
            if isinstance(b.get("react"), list):
                b["react"] = {r["id"]: r["emotion"] for r in b["react"] if r.get("id") and r.get("emotion")}
            if not b.get("react"):
                b.pop("react", None)
            for k in ("emote", "shot", "pose"):
                if not b.get(k) or b[k] == "none":
                    b.pop(k, None)
    return repair(data)


def generate_story(idea, cfg, attempts=3, ask=None, length="short", room=None, critic=None, cast_book=None):
    """Write a story with Gemini in a writers'-room flow: bible (characters, narrator, gags, setups) -> script ->
    head-writer critique -> one punch-up rewrite when any score is under CRITIC_PASS. Validation errors go back to the
    model so it can fix them (up to `attempts`). With an injected `ask`, the bible and critique passes run only when
    `room` / `critic` are injected too. `cast_book` (film_cast) offers returning characters and keeps their look."""
    if length not in LENGTHS:
        raise ValueError(f"length must be one of {', '.join(LENGTHS)}")
    if ask is None:
        from .script_gen import gemini_json
        wait = 150 if length == "long" else 60

        def ask(prompt):
            return gemini_json(prompt, STORY_SCHEMA, cfg, temperature=0.95, timeout=wait)
        room = room or (lambda prompt: gemini_json(prompt, BIBLE_SCHEMA, cfg, temperature=1.0, timeout=90))
        critic = critic or (lambda prompt: gemini_json(prompt, CRITIC_SCHEMA, cfg, temperature=0.3, timeout=90))
    returning = film_cast.brief(film_cast.regulars(cast_book)) if cast_book else ""
    base = f"{story_brief(length)}\n\nLesson or idea to build the story around: {idea}"
    bible = None
    if room:
        try:
            bible = room(bible_prompt(idea, length) + returning)
            log(f"Story bible: {str(bible.get('premise', ''))[:100]}")
        except Exception as e:  # noqa: BLE001  a missing bible weakens the script but should not stop it
            log(f"Story bible skipped: {e}")
    if bible:
        base += ("\n\nFollow this writers'-room bible closely: keep every character's catchphrase, quirk and voice style, "
                 "use the narrator persona, write the listed jokes in, and pay off every setup.\n"
                 + json.dumps(bible, ensure_ascii=False))
    elif returning:
        base += returning

    def draft(prompt):
        data, problem = None, None
        for attempt in range(1, attempts + 1):
            data = _from_model(ask(prompt))
            if cast_book:
                film_cast.apply(data, cast_book)
                data = repair(data)
            try:
                validate(data)
                return data, None
            except ValueError as error:
                problem = error
                log(f"Story draft {attempt} needs fixes; asking again")
                prompt = (f"{base}\n\nYour previous draft had these problems:\n{error}\n\n"
                          f"Previous draft:\n{json.dumps(data, ensure_ascii=False)[:40000]}\n\nReturn the corrected full story.")
        return data, problem

    data, problem = draft(base)
    if problem:
        raise problem
    review = None
    if critic:
        try:
            review = critic(critic_prompt(data))
        except Exception as e:  # noqa: BLE001
            log(f"Story critique skipped: {e}")
    if review:
        scores = {k: int(review.get(k) or 0) for k in CRITIC_SCORES}
        log("Story scores: " + ", ".join(f"{k} {v}" for k, v in scores.items()))
        if min(scores.values()) < CRITIC_PASS:
            notes = "\n".join(f"- {n}" for n in review.get("notes", []))
            log("Punching up the script")
            better, problem = draft(f"{base}\n\nA head writer scored your draft {scores}. Apply every note:\n{notes}\n\n"
                                    f"Draft:\n{json.dumps(data, ensure_ascii=False)[:40000]}\n\n"
                                    "Return the full improved story: funnier, sharper characters, same rules.")
            if problem:
                log("Punch-up draft failed validation; keeping the first draft")
            else:
                data = better
        data["review"] = {"scores": scores, "notes": review.get("notes", [])}
    if bible:
        data["bible"] = bible
    data["length"] = length
    GENERATED.mkdir(parents=True, exist_ok=True)
    target = GENERATED / f"{data['name']}.json"
    target.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"Story written: {target}")
    return target


# ───────────────────────── voices ─────────────────────────
def _voice_of(story, who):
    c = story["narrator"] if who == "narrator" else story["cast"][who]
    return {"voice": c.get("voice", "bm_fable"), "speed": float(c.get("speed", 1.0)), "pitch": float(c.get("pitch", 0))}


def _pitch(audio, sr, semitones, work, tag):
    semitones = max(-5.0, min(5.0, semitones))
    if not semitones:
        return audio
    ratio = 2 ** (semitones / 12)
    src, dst = work / f"pitch_{tag}.wav", work / f"pitch_{tag}_out.wav"
    sf.write(src, audio, sr)
    run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af",
         f"asetrate={int(sr * ratio)},aresample={sr},atempo={1 / ratio:.6f}", "-ar", str(sr), str(dst)])
    out, _ = sf.read(dst, dtype="float32")
    return out


HINDI_EDGE = "hi-IN-MadhurNeural"  # Hinglish narration: Edge first, Kokoro's Hindi voice when Edge is unreachable
HINDI_KOKORO = "hm_omega"


def hindi_engine():
    """"edge" unless edge_tts is missing or FILM_HINDI_VOICE=kokoro; chosen once per recording run."""
    if os.environ.get("FILM_HINDI_VOICE") == "kokoro" or importlib.util.find_spec("edge_tts") is None:
        return "kokoro"
    return "edge"


def _speak_kokoro(text, voice, speed, lang):
    samples, sr = tts._kokoro().create(tts.spoken(text, "hi" if lang == "hi" else "en"), voice=voice, speed=speed, lang=lang)
    return np.asarray(samples, dtype=np.float32), sr


def _speak_edge(text, voice, work, tag, speed=1.0):
    import asyncio
    mp3, _ = asyncio.run(tts._edge_one(tts.spoken(text, "hi"), voice, f"{round((speed - 1) * 100):+d}%"))
    if not mp3:
        raise RuntimeError("Edge returned no audio")
    src, dst = work / f"edge_{tag}.mp3", work / f"edge_{tag}.wav"
    src.write_bytes(mp3)
    run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-ac", "1", "-ar", "24000", str(dst)])
    audio, sr = sf.read(dst, dtype="float32")
    return audio, sr


def speak(text, who, story, work, tag, engine=None):
    v = _voice_of(story, who)
    if story.get("lang") == "hi":
        if engine == "edge":
            audio, sr = _speak_edge(text, (story.get("narrator") or {}).get("edge_voice", HINDI_EDGE), work, tag)
        else:
            audio, sr = _speak_kokoro(text, HINDI_KOKORO, v["speed"], "hi")
    else:
        voice = v["voice"] if v["voice"] in tts._kokoro().get_voices() else "am_michael"
        audio, sr = _speak_kokoro(text, voice, v["speed"], "en-gb" if voice.startswith("b") else "en-us")
    audio = tts._trim(audio, sr)
    return _pitch(audio, sr, v["pitch"], work, tag), sr


def _ending_line(story):
    """What the narrator says over the closing card: the answer for an explainer, the moral for a tale.
    A story with its own `end_label` (serial parts) speaks its closing line as written."""
    if story.get("end_label"):
        return story["moral"]
    if story.get("lang") == "hi" and is_explainer(story):
        return "तो जवाब ये है। " + story["moral"]
    return ("So, the answer. " if is_explainer(story) else "The moral of the story. ") + story["moral"]


def _signature(story):
    keep = {"cast": {k: [c.get("voice"), c.get("speed"), c.get("pitch")] for k, c in story["cast"].items()},
            "narrator": story.get("narrator"), "lines": [story["title"], _ending_line(story)] +
            [(b["who"], b["text"]) for s in story["scenes"] for b in s["beats"]]}
    if story.get("lang"):  # only when set, so older films keep their recorded voices
        keep["lang"] = story["lang"]
    return hashlib.sha256(json.dumps(keep, sort_keys=True).encode()).hexdigest()


def record_voices(story, work):
    """One audio clip per spoken line (title, every beat, the moral). Cached until a line or voice changes."""
    cache = work / "film_voices.json"
    sig = _signature(story)
    if cache.exists():
        data = json.loads(cache.read_text(encoding="utf-8"))
        if data.get("signature") == sig and all((work / f).exists() for f in data["files"].values()):
            log("Using the recorded character voices")
            return data
    lines = [("title", "narrator", story["title"])]
    for i, s in enumerate(story["scenes"]):
        for j, b in enumerate(s["beats"]):
            lines.append((f"s{i}b{j}", b["who"], b["text"]))
    lines.append(("moral", "narrator", _ending_line(story)))
    engine = hindi_engine() if story.get("lang") == "hi" else "kokoro"

    def record(engine):
        files, durations, sr = {}, {}, None
        for key, who, text in lines:
            log(f"Recording {who}: {text[:48]}")
            audio, sr = speak(text, who, story, work, key, engine)
            sf.write(work / f"line_{key}.wav", audio, sr)
            files[key] = f"line_{key}.wav"
            durations[key] = len(audio) / sr
        return files, durations, sr

    try:
        files, durations, sr = record(engine)
    except Exception as e:  # noqa: BLE001  one narrator per film: start over with Kokoro rather than mix two voices
        if engine != "edge":
            raise
        log(f"Edge voice failed ({e}); recording the whole film with Kokoro")
        engine = "kokoro"
        files, durations, sr = record(engine)
    data = {"signature": sig, "sr": sr, "files": files, "durations": durations, "engine": engine}
    cache.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


# ───────────────────────── timeline ─────────────────────────
def _words(text, a, b):
    """Spread frame times over a spoken line, weighting longer words and pauses after punctuation."""
    tokens = text.split()
    weights = [len(t) + 2 + (5 if t[-1] in ",;:" else 0) + (9 if t[-1] in ".!?" else 0) for t in tokens]
    total, at, out = sum(weights), float(a), []
    for tok, w in zip(tokens, weights):
        end = at + (b - a) * w / total
        out.append({"t": tok, "a": round(at), "b": max(round(at) + 1, round(end) - 1)})
        at = end
    return out


def build_timeline(story, voices):
    """Absolute seconds for every line, then the frame spec the browser renders. Narration is never retimed."""
    d = voices["durations"]
    title_audio = 0.35
    t_title = max(2.8, title_audio + d["title"] + 0.8)
    t = t_title
    scenes, previous = [], set()
    clips = [{"key": "title", "start": title_audio}]
    for i, s in enumerate(story["scenes"]):
        beats, a = [], t
        ids = [x["id"] for x in s["stage"]]
        for j, b in enumerate(s["beats"]):
            key, dur = f"s{i}b{j}", d[f"s{i}b{j}"]
            gap = .38 if b["who"] == "narrator" else .3
            if j == len(s["beats"]) - 1:
                gap += .5
            start = t + .08 if j else t + .45
            end = start + dur + gap
            beats.append(dict(b, key=key, a_s=t, b_s=end, v_s=start, d_s=dur))
            clips.append({"key": key, "start": start})
            t = end
        scenes.append({"a_s": a, "b_s": t, "ids": ids, "scene": s, "beats": beats, "previous": set(previous)})
        previous = set(ids)
    freeze_a = None
    if story.get("freeze"):  # hold the cliffhanger frame before the end card (frames copied after drawing)
        freeze_a = t
        t += FREEZE_SECONDS
    moral_start = t + .9
    t_moral = moral_start
    clips.append({"key": "moral", "start": t_moral})
    total = t_moral + d["moral"] + 2.6
    f = lambda sec: round(sec * FPS)
    frames = f(total)
    spec_scenes = []
    positions = blocking(story)
    for n, sc in enumerate(scenes):
        a, b = f(sc["a_s"]), f(sc["b_s"])
        stage = [{"id": x["id"], "slot": x["slot"], "exit": "walk" if x.get("exit") else "none",
                  **({"scale": x["scale"]} if x.get("scale") else {})} for x in sc["scene"]["stage"]]
        beats = []
        for k, bt in enumerate(sc["beats"]):
            ba = a if k == 0 else f(bt["a_s"])
            bb = b if k == len(sc["beats"]) - 1 else f(sc["beats"][k + 1]["a_s"])
            va, vb = f(bt["v_s"]), f(bt["v_s"] + bt["d_s"])
            at, to = positions[n][k]
            item = {"a": ba, "b": bb, "who": bt["who"], "text": bt["text"], "emotion": bt.get("emotion", "neutral"),
                    "words": _words(bt["text"], va, vb), "at": at, "to": to}
            for opt in ("emote", "shot", "pose", "react", "emote_who", "verdict", "stat", "show"):
                if bt.get(opt):
                    item[opt] = bt[opt]
            beats.append(item)
        scene = {"a": a, "b": b, "label": sc["scene"].get("label", ""), "bg": sc["scene"].get("bg", "meadow"),
                 "time": sc["scene"].get("time", "day"), "weather": sc["scene"].get("weather", "none"),
                 "transition": sc["scene"].get("transition", TRANSITIONS[n % len(TRANSITIONS)]),
                 "props": sc["scene"].get("props", []), "stage": stage, "beats": beats}
        scene.update({k: sc["scene"][k] for k in ("place", "era", "era_sub", "tag") if sc["scene"].get(k)})
        if sc["scene"].get("board"):
            scene["board"] = dict(sc["scene"]["board"], at=_board_times(sc["scene"]["board"], beats, a, b))
        spec_scenes.append(scene)
    explainer = is_explainer(story)
    hindi = story.get("lang") == "hi"
    spec = {"frames": frames, "fps": FPS,
            "title": {"a": 0, "b": f(t_title), "text": story["title"], "logline": story["logline"],
                      "series": story.get("series") or (EXPLAINER_SERIES if explainer else SERIES)},
            "moral": {"a": f(moral_start - .2), "b": frames,
                      "label": story.get("end_label") or (("जवाब" if hindi else "THE ANSWER") if explainer else "THE MORAL"),
                      "text": story["moral"],
                      "cta": story.get("cta") or (("COMMENTS में बताओ" if hindi else EXPLAINER_CTA) if explainer else CTA)},
            "cast": {k: {"name": c["name"], "color": c["color"], "outfit": c.get("outfit", {}),
                         "species": c.get("species", "human")} for k, c in story["cast"].items()},
            "scenes": spec_scenes}
    for key in ("grade", "tint", "host", "lang"):
        if story.get(key):
            spec[key] = story[key]
    if freeze_a is not None:
        spec["freeze"] = {"a": f(freeze_a), "b": f(freeze_a) + round(FREEZE_SECONDS * FPS)}
    return spec, clips, total


# ───────────────────────── sound ─────────────────────────
SR = 48000


def _tone(freq, length, decay=9.0, sweep=0.0, kind="sine"):
    t = np.arange(round(length * SR)) / SR
    phase = 2 * np.pi * (freq * t + sweep * t * t / 2)
    wave = np.sin(phase) if kind == "sine" else np.sign(np.sin(phase)) * .5
    return (wave * np.exp(-t * decay)).astype(np.float32)


def _place(buf, clip, at):
    i = round(at * SR)
    if i < 0 or i >= len(buf):
        return
    end = min(len(buf), i + len(clip))
    buf[i:end] += clip[:end - i]


def effects(spec, total):
    """Whooshes, emote stings, thunder and the moral chime, placed on the film's own frame times."""
    rng = np.random.default_rng(1969)
    n = round(total * SR)
    sfx, ambient = np.zeros(n, np.float32), np.zeros(n, np.float32)

    def whoosh(at, length=.45):
        t = np.arange(round(length * SR)) / SR
        _place(sfx, (rng.normal(0, .3, len(t)) * np.sin(np.pi * t / length) ** 2).astype(np.float32), at)

    def phrase(notes, at, step=.1, decay=7.0):
        for i, f in enumerate(notes):
            _place(sfx, _tone(f, .5, decay) * .8, at + i * step)

    whoosh(.1, .6)
    phrase([880, 1175, 1568], .2)
    for sc in spec["scenes"]:
        if sc["a"] > spec["title"]["b"] - 2:
            whoosh(sc["a"] / FPS - .12)
        for b in sc["beats"]:
            at = b["a"] / FPS + .1
            e = b.get("emote")
            if e == "!":
                _place(sfx, _tone(660, .25, 10, kind="sq"), at); _place(sfx, _tone(880, .3, 9, kind="sq"), at + .09)
            elif e == "?":
                _place(sfx, _tone(440, .35, 6, sweep=500), at)
            elif e == "idea":
                phrase([784, 988, 1175, 1568], at, .07, 6)
            elif e == "music":
                phrase([523, 659, 523, 784], at, .12, 5)
            elif e == "sparkle":
                phrase([1319, 1760, 2093], at, .06, 8)
            elif e in ("heart", "star"):
                phrase([1047, 1319, 1568], at, .1, 5)
            elif e == "sad":
                _place(sfx, _tone(330, .8, 3.5, sweep=-160), at)
            elif e == "sweat":
                _place(sfx, _tone(1400, .18, 18, sweep=-900), at)
            elif e == "anger":
                _place(sfx, _tone(110, .4, 5, kind="sq"), at)
            elif e == "zzz":
                _place(sfx, _tone(260, 1.0, 2.5, sweep=-90), at)
            if b.get("stat"):  # soft two-note ping as the number card rises
                phrase([1047, 1568], at, .08, 8)
            if b.get("verdict"):  # stamp thud as the verdict lands near the end of the line
                words = b.get("words") or []
                hit = words[max(0, len(words) - 3)]["a"] / FPS if words else at
                t = np.arange(round(.3 * SR)) / SR
                _place(sfx, _tone(85, .3, 11) * 1.3 +(rng.normal(0, .25, len(t)) * np.exp(-t * 30)).astype(np.float32), hit)
        if sc["weather"] == "rain":
            a, b = sc["a"] / FPS, sc["b"] / FPS
            k = round((b - a) * SR)
            noise = rng.normal(0, .5, k).astype(np.float32)
            i = round(a * SR)
            ambient[i:i + k] += noise[:max(0, min(k, n - i))] if i + k <= n else noise[:n - i]
        if sc["weather"] == "lightning":
            for f0 in range(sc["a"], sc["b"]):
                if f0 % 150 == 0:
                    length = 1.6
                    t = np.arange(round(length * SR)) / SR
                    _place(sfx, (rng.normal(0, .5, len(t)) * np.exp(-t * 2.2) * np.sin(2 * np.pi * 45 * t)).astype(np.float32) * 1.4, f0 / FPS)
    if spec.get("freeze"):  # the cliffhanger hit as the frame freezes
        t = np.arange(round(.5 * SR)) / SR
        _place(sfx, _tone(70, .5, 6) * 1.4 + (rng.normal(0, .3, len(t)) * np.exp(-t * 25)).astype(np.float32),
               spec["freeze"]["a"] / FPS)
    if spec.get("grade") == "drama":  # low boom with a short riser into it instead of the happy chime
        at = spec["moral"]["a"] / FPS + .05
        t = np.arange(round(.6 * SR)) / SR
        _place(sfx, (rng.normal(0, .25, len(t)) * (t / .6) ** 2).astype(np.float32), max(0.0, at - .6))
        _place(sfx, _tone(55, 2.2, 3) * 1.5, at)
    else:
        phrase([523, 659, 784, 1047, 1319], spec["moral"]["a"] / FPS + .05, .13, 4)
    return sfx, ambient


def mix_audio(spec, clips, voices, total, work, seed):
    n = round(total * SR)
    voice = np.zeros(n, np.float32)
    for c in clips:
        audio, sr = sf.read(work / voices["files"][c["key"]], dtype="float32")
        if sr != SR:
            from scipy.signal import resample_poly
            import math
            div = math.gcd(sr, SR)
            audio = resample_poly(audio, SR // div, sr // div).astype(np.float32)
        i = round(c["start"] * SR)
        voice[i:i + len(audio)] += audio[:max(0, n - i)]
    sf.write(work / "film_voice.wav", voice, SR)
    sfx, ambient = effects(spec, total)
    sf.write(work / "film_sfx.wav", sfx, SR, subtype="PCM_24")
    spec_mix = importlib.util.spec_from_file_location("film_level_mix", KIT / "tools/mix.py")
    mixer = importlib.util.module_from_spec(spec_mix)
    spec_mix.loader.exec_module(mixer)
    track = music.get_music(total, work, seed)
    bed = mixer.read(track["path"])
    if len(bed) < n:
        bed = np.tile(bed, (int(np.ceil(n / len(bed))), 1))
    bed = bed[:n].copy()
    amb = np.repeat(ambient[:, None], 2, axis=1)
    if np.any(amb):
        bed += amb * (np.sqrt(np.mean(bed ** 2)) * .5 / max(np.sqrt(np.mean(amb ** 2)), 1e-9))
    narration = np.repeat(voice[:, None], 2, axis=1)
    mixed, levels = mixer.lock_levels(narration, bed, np.repeat(sfx[:, None], 2, axis=1))
    target = work / "film_mix.wav"
    sf.write(target, mixed, SR, subtype="PCM_24")
    (work / "film_mix.levels.json").write_text(json.dumps(levels, indent=2), encoding="utf-8")
    measured = run(["ffmpeg", "-hide_banner", "-i", str(target), "-af", "loudnorm=I=-14:TP=-1.5:print_format=json", "-f", "null", "-"])
    found = re.search(r'\{\s*"input_i".*?\}', measured.stderr, re.S)
    loudness = float(json.loads(found.group(0))["input_i"]) if found else -14.0
    return target, 10 ** ((-14 - loudness) / 20), levels


# ───────────────────────── frames ─────────────────────────
def prepare_web(spec, work, look=DEFAULT_LOOK):
    web = Path(work) / "film_web"
    (web / "fonts").mkdir(parents=True, exist_ok=True)
    (web / "lib").mkdir(exist_ok=True)
    for src, name in engine_sources(look):
        shutil.copy2(src, web / name)
    for name in ("Poppins-ExtraBold.ttf", "Poppins-SemiBold.ttf", "Anton-Regular.ttf", "NotoSansDevanagari-Bold.ttf",
                 "Caveat[wght].ttf"):
        shutil.copy2(FONTS / name, web / "fonts" / name)
    node = shutil.which("node")
    if not node:
        raise RuntimeError("Node 22.6+ is required for the cartoon kit")
    strip = ("const fs=require('node:fs'),m=require('node:module');"
             "fs.writeFileSync(process.argv[2],m.stripTypeScriptTypes(fs.readFileSync(process.argv[1],'utf8'),{mode:'transform'})"
             "+'\\n'+fs.readFileSync(process.argv[3],'utf8'));")
    run([node, "-e", strip, str(KIT / "runtime/lib/toon.ts"), str(web / "toon.js"), str(KIT / "engine/roman.js")])
    (web / "spec.json").write_text(json.dumps(spec), encoding="utf-8")
    return web


def default_workers():
    return max(1, min(8, (os.cpu_count() or 2) // 2))


def chunks(frames, workers):
    """Split a frame list into contiguous runs, one per browser worker, as render.mjs selections."""
    workers = max(1, min(workers, len(frames)))
    size = -(-len(frames) // workers)
    parts = [frames[i:i + size] for i in range(0, len(frames), size)]
    out = []
    for part in parts:
        runs, start, prev = [], part[0], part[0]
        for x in part[1:]:
            if x != prev + 1:
                runs.append(f"{start}-{prev}" if prev > start else str(start))
                start = x
            prev = x
        runs.append(f"{start}-{prev}" if prev > start else str(start))
        out.append(",".join(runs))
    return out


def draw_frames(spec, work, frame_list, folder, workers=None, look=DEFAULT_LOOK):
    """Render frames with several headless browsers at once; every frame is pure, so the split is invisible."""
    web = prepare_web(spec, work, look)
    frames = Path(work) / folder
    if frames.exists() and len(frame_list) == spec["frames"]:
        shutil.rmtree(frames)
    frames.mkdir(exist_ok=True)
    node = shutil.which("node") or "node"
    jobs = [subprocess.Popen([node, str(KIT / "film/render.mjs"), str(web.resolve()), str(frames.resolve()), sel],
                             env=cartoon._environment(), cwd=ROOT, stdout=subprocess.DEVNULL if i else None)
            for i, sel in enumerate(chunks(sorted(frame_list), workers or default_workers()))]
    failed = [j for j in jobs if j.wait()]
    if failed:
        raise RuntimeError("Film rendering failed; check Node, Playwright and Chromium")
    missing = [f for f in frame_list if not (frames / f"f{f:04d}.jpg").exists()]
    if missing:
        raise RuntimeError(f"Film rendering skipped {len(missing)} frames, first {missing[0]}")
    return frames


def apply_freeze(frames_dir, freeze):
    """Copy the first frame of the freeze window over the rest of it, so the cliffhanger holds still."""
    frames_dir = Path(frames_dir)
    held = (frames_dir / f"f{freeze['a']:04d}.jpg").read_bytes()
    for i in range(freeze["a"] + 1, freeze["b"]):
        (frames_dir / f"f{i:04d}.jpg").write_bytes(held)
    return freeze["b"] - freeze["a"]


def key_moments(spec):
    marks = [min(spec["frames"] - 1, spec["title"]["b"] // 2)]
    for sc in spec["scenes"]:
        marks += [min(sc["b"] - 1, b["a"] + 40) for b in sc["beats"][::2]]
    marks.append(spec["frames"] - 40)
    return marks


def stills(spec, work, look=DEFAULT_LOOK, workers=None):
    from PIL import Image
    marks = key_moments(spec)
    frames = draw_frames(spec, work, sorted(set(marks)), "film_stills", workers, look)
    cols = 4
    w, h = frame_size(look)
    cw, ch = w // 4, h // 4  # 270x480 cells for vertical looks, 480x270 for wide ones
    rows = (len(marks) + cols - 1) // cols
    sheet = Image.new("RGB", (cw * cols, ch * rows), "#14243c")
    for i, m in enumerate(marks):
        with Image.open(frames / f"f{m:04d}.jpg") as im:
            sheet.paste(im.resize((cw, ch)), ((i % cols) * cw, (i // cols) * ch))
    target = Path(work) / "film-look.jpg"
    sheet.save(target, quality=90)
    return target


# ───────────────────────── metadata ─────────────────────────
def explainer_metadata(story, spec, total, chapters, acts):
    """Title, description and tags in the explainer layout: question title, chapters, key numbers, sources."""
    numbers = [f"{b['stat']['value']} {b['stat'].get('label', '').lower()}".strip()
               for sc in spec["scenes"] for b in sc["beats"] if b.get("stat")]
    sources = [f"{x['title']}: {x['url']}" for x in story["sources"]]
    tags = list(story["tags"]) if story.get("tags") else [t.strip() for t in story.get("theme", "").split(",") if t.strip()] + \
        ["tech history", "what if", "explained", "myth check", "animated explainer"]
    question = story.get("question") or "What do you think? Tell us in the comments."
    description = "\n\n".join(part for part in (
        story["logline"], "CHAPTERS\n" + "\n".join(chapters),
        "KEY NUMBERS\n" + "\n".join(numbers) if numbers else "", "SOURCES\n" + "\n".join(sources),
        f"{question}\n\n{EXPLAINER_NOTE}\n{DISCLOSURE.replace('Original story. ', '')}",
        story.get("hashtags") or "#techhistory #explained #whatif") if part)
    return {"title": story["title"][:100], "description": description, "tags": tags[:12], "moral": story["moral"],
            "seconds": round(total, 1), "acts": acts, "ai_disclosure": DISCLOSURE, "pinned_comment": question,
            "sources": story["sources"]}


def metadata(story, spec, total):
    chapters, acts = ["0:00 Intro"], []
    for sc in spec["scenes"]:
        chapters.append(f"{int(sc['a'] / FPS // 60)}:{int(sc['a'] / FPS % 60):02d} {sc['label'].title()}")
        acts.append(sc["label"])
    if is_explainer(story):
        return explainer_metadata(story, spec, total, chapters, acts)
    cast = ", ".join(c["name"] for c in story["cast"].values())
    kids = story.get("audience", "kids") == "kids"  # "general" stories skip the kids tags
    tags = ["cartoon", "animated story", *(["story for kids"] if kids else ["what if"]), "moral story",
            *(["bedtime story"] if kids else ["science explained"]), "life lessons"] + \
        [t.strip() for t in story.get("theme", "").split(",") if t.strip()]
    return {"title": f"{story['title']} | Animated Story with a Moral", "description":
            f"{story['logline']}\n\nStarring {cast}.\n\nThe moral: {story['moral']}\n\n" +
            "\n".join(chapters) + f"\n\n{DISCLOSURE}\n#animation #story #moral", "tags": tags[:12],
            "moral": story["moral"], "seconds": round(total, 1), "acts": acts, "ai_disclosure": DISCLOSURE,
            "pinned_comment": f"The moral: {story['moral']} Which character were you in this story?"}


# ───────────────────────── pipeline ─────────────────────────
def engine_hash(spec, look=DEFAULT_LOOK):
    digest = hashlib.sha256(json.dumps(spec, sort_keys=True).encode())
    digest.update(look.encode())
    for src, _ in engine_sources(look):
        digest.update(src.read_bytes())
    return digest.hexdigest()


def open_loop_notes(spec, total):
    """Stretches over 90 s where no line opens a new question or turn (matters for --long films)."""
    from . import shorts_playbook
    timed = [(b["a"] / FPS, b["text"]) for sc in spec["scenes"] for b in sc["beats"]]
    return [f"no new question or turn from {g['from']:.0f}s to {g['to']:.0f}s ({g['seconds']:.0f}s)"
            for g in shorts_playbook.open_loop_gaps(timed, total)]


def produce(story, work, still_only=False, long_form=False, workers=None, look=DEFAULT_LOOK):
    voices = record_voices(story, work)
    spec, clips, total = build_timeline(story, voices)
    spec["look"] = look  # the flat engine switches to the explainer grade and cards on this
    retention = open_loop_notes(spec, total)
    for note in retention:
        log(f"  retention tip: {note}")
    if total > MAX_SECONDS and not long_form:
        raise ValueError(f"Film is {total:.0f}s, over the {MAX_SECONDS}s Shorts limit; pass --long for a regular upload")
    log(f"Film: {total:.1f}s, {len(spec['scenes'])} scenes, {spec['frames']} frames, {look} look")
    (work / "film_spec.json").write_text(json.dumps(spec, indent=1), encoding="utf-8")
    if still_only:
        return stills(spec, work, look, workers), None
    seed = int(hashlib.sha256(story["name"].encode()).hexdigest()[:8], 16)
    mix, gain, levels = mix_audio(spec, clips, voices, total, work, seed)
    frames = Path(work) / "film_frames"
    marker = frames / "spec.json"
    web_hash = engine_hash(spec, look)
    if (marker.exists() and marker.read_text() == web_hash
            and len(list(frames.glob("f*.jpg"))) == spec["frames"]):
        log("Using the matching rendered frames")
    else:
        n = workers or default_workers()
        log(f"Drawing {spec['frames']} frames with {n} browser workers…")
        frames = draw_frames(spec, work, list(range(spec["frames"])), "film_frames", n, look)
        marker.write_text(web_hash)
    if spec.get("freeze"):
        apply_freeze(frames, spec["freeze"])
    OUT.mkdir(exist_ok=True)
    output = OUT / f"film_{slugify(story['name'])}.mp4"
    run(["ffmpeg", "-y", "-v", "error", "-framerate", str(FPS), "-i", str(frames / "f%04d.jpg"), "-i", str(mix),
         "-af", f"volume={gain:.6f},alimiter=limit=0.75:level=false:latency=true,aresample=48000",
         "-frames:v", str(spec["frames"]), "-vf", "scale=in_range=pc:out_range=tv,format=yuv420p", "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-profile:v", "high",
         "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-t", f"{total:.3f}", "-movflags", "+faststart", str(output)])
    render.limit_true_peak(output)
    cover = render.extract_cover(output, spec["title"]["b"] / FPS * .7)
    meta = metadata(story, spec, total)
    meta["cover"] = str(cover)
    meta["levels"] = levels
    meta["look"] = look
    meta["retention_notes"] = retention
    output.with_suffix(".json").write_text(json.dumps({"meta": meta, "story": story, "spec_file": str(work / "film_spec.json")},
                                                      indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"Ready for review: {output}")
    return output, meta


def _posted_names(hist):
    return {r["name"] for r in hist.get("films", []) if r.get("film_id")}


def next_story(length=None):
    """Name of the first story (assets/stories, then data/stories) with no uploaded film, else None.
    With `length`, only stories of that length count (stories without a `length` field are short)."""
    posted = _posted_names(load_history())
    for p, s in list_stories():
        name = s.get("name") or slugify(s.get("title", p.stem))
        if name not in posted and (length is None or s.get("length", "short") == length):
            return p.stem
    return None


LESSON_IDEAS = [
    "think before you click a link", "backups save you when things break", "update your apps before they break",
    "strangers online are not always who they say", "take breaks from screens", "ask for help early",
    "be kind in group chats", "double-check before you share news", "a strong password is a secret",
    "patience beats rushing a build", "share credit with your team", "admit mistakes fast",
    "curiosity beats fear of new tech", "small habits prevent big failures", "listen before you fix",
    "do not trust a too-good-to-be-true offer", "protect your privacy online", "fail, learn, try again",
    "teamwork beats a lone genius", "honesty even when it is hard", "slow down and read the fine print",
    "an old tool can still be the best", "respect other people's work", "start small and keep going",
    "do not copy, create your own", "save your work often", "screens are tools, not masters",
    "say thank you to helpers", "test before you launch", "share what you know",
]


def auto_idea():
    """First lesson idea not yet used by a saved story (recorded in its `idea` field); cycles when all used."""
    stories = list_stories()
    used = {s.get("idea") for _, s in stories}
    return next((i for i in LESSON_IDEAS if i not in used), LESSON_IDEAS[len(stories) % len(LESSON_IDEAS)])


def upload_film(story, output, meta, cfg):
    """Upload the film as a regular 16:9 video. Records the YouTube ID in history under `films`."""
    from . import upload
    if not upload.credentials_present():
        raise RuntimeError("YouTube credentials missing (YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN)")
    hist = load_history()
    records = hist.setdefault("films", [])
    record = next((r for r in records if r["name"] == story["name"]), None)
    if record is None:
        record = {"name": story["name"], "title": story["title"], "date": dt.date.today().isoformat()}
        record.update({k: story[k] for k in ("niche", "topic") if story.get(k)})  # src/sketch_plan.py reads these
        records.append(record)
    if record.get("film_id"):
        log(f"Already posted: https://youtu.be/{record['film_id']}")
        return record
    if record.get("pending_upload"):
        raise RuntimeError(f"Uncertain film upload for {story['name']}; reconcile its YouTube ID in history before retrying")
    record["pending_upload"] = True  # persist intent before the external write
    save_history(hist)
    cfg = {**cfg, "upload": {**cfg["upload"], "contains_synthetic_media": True,  # AI disclosure stays on
                             **({"language": "hi"} if story.get("lang") == "hi" else {})}}
    record["film_id"] = upload.upload_video(output, meta, cfg)
    if meta.get("publish_at"):  # deferred by the daily post cap
        record["publish_at"] = meta["publish_at"]
    record.pop("pending_upload", None)
    save_history(hist)
    log(f"Film live: https://youtu.be/{record['film_id']}")
    try:
        upload.set_thumbnail(record["film_id"], meta["cover"])
    except Exception as e:  # noqa: BLE001
        log(f"  custom thumbnail skipped: {e}")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("story", nargs="?", type=Path)
    parser.add_argument("--next", action="store_true", help="pick the first story not yet uploaded")
    parser.add_argument("--upload", action="store_true", help="upload the finished film to YouTube (implies --long)")
    parser.add_argument("--stills", action="store_true", help="only render a contact sheet of key moments")
    parser.add_argument("--generate", metavar="IDEA", help="write a new story with Gemini, then render it")
    parser.add_argument("--auto", action="store_true", help="next unposted story, else write a new one with Gemini")
    parser.add_argument("--length", choices=("short", "long"), default="short",
                        help="story length for --generate/--auto: short (a Short, under 2 min) or long (4-6 min episode)")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--all", action="store_true", help="render every story in assets/stories and data/stories")
    parser.add_argument("--long", action="store_true", help="allow films over the 3-minute Shorts limit")
    parser.add_argument("--look", choices=LOOKS, help="world = inked 3D world (default), flat = 2D stage, "
                        "explainer = muted 2D stage with data cards (default for format: explainer stories)")
    parser.add_argument("--workers", type=int, help=f"parallel browser renderers (default {default_workers()})")
    args = parser.parse_args()
    if args.list:
        for p, s in list_stories():
            print(f"{p.stem:24} {s.get('title', '')}  |  {s.get('moral', '')}")
        return
    if args.all:
        paths = [p for p, _ in list_stories()]
    elif args.generate:
        paths = [generate_story(args.generate, load_config(), length=args.length, cast_book=film_cast.load())]
    elif args.auto:
        pick = next_story(args.length)
        if pick:
            paths = [Path(pick)]
        else:
            idea = auto_idea()
            log(f"No unposted story; writing a {args.length} one about: {idea}")
            path = generate_story(idea, load_config(), length=args.length, cast_book=film_cast.load())
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            data["idea"] = idea
            Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
            paths = [Path(path)]
    elif args.next:
        pick = next_story()
        if not pick:
            log("Every story is already posted")
            return
        paths = [Path(pick)]
    elif args.story:
        paths = [args.story]
    else:
        parser.error("give a story file, --next, --generate IDEA, --all or --list")
    for path in paths:
        story = load_story(path)
        work = OUT / ("work_film_" + slugify(story["name"]))
        work.mkdir(parents=True, exist_ok=True)
        look = look_for(story, args.look)
        long_form = args.long or args.upload or story.get("length") == "long" or look in WIDE_LOOKS
        result, meta = produce(story, work, args.stills, long_form, args.workers, look)
        log(str(result))
        if not meta:
            continue
        teasers = []
        if wants_teasers(story, look):
            spec = json.loads((work / "film_spec.json").read_text(encoding="utf-8"))
            teasers = film_teasers.make(story, result, spec)
        if args.upload:
            cfg = load_config()
            upload_film(story, result, meta, cfg)
            book = film_cast.load()
            film_cast.save(film_cast.remember(story, story.get("bible"), book, dt.date.today().isoformat()))
            if teasers:
                hist = load_history()
                rec = next(r for r in hist["films"] if r["name"] == story["name"])
                film_teasers.upload_all(story, teasers, rec, {**cfg, "upload": {**cfg["upload"], "contains_synthetic_media": True}},
                                        DISCLOSURE, lambda: save_history(hist))


if __name__ == "__main__":
    main()
