"""Serial stories: multi-part cliffhanger seasons drawn with the Tech Pop Tales cartoon engine.

python -m src.serial --write [--genre tech_mystery|drama] [--idea "..."] [--parts 4]   # plan + write a season
python -m src.serial <season> --part 2 [--stills] [--look world|flat]                   # render one part for review
python -m src.serial --next [--upload]       # workflow: post the next part (starts a new season when none is active)
python -m src.serial --list

A season is planned before any part is written: a central secret, twists with setups planted in earlier
parts, characters who hide something and change. Every part is a 60-100 s vertical Short that opens on a
recap (from part 2), ends on a cliffhanger (except the finale), holds the last frame and closes on a
TO BE CONTINUED card. Seasons live in data/serials/<slug>/ (season.json + part-<n>.json).
Spec: docs/superpowers/specs/2026-11-29-serial-stories-design.md
"""
import json

GENRES = ("tech_mystery", "drama")
PARTS_DEFAULT = 4
PARTS_RANGE = (3, 5)
TINTS = {"night_blue": "#3a5a9a", "amber": "#b07a30", "green_noir": "#3f7a5a"}
CLIFF_KINDS = ("reveal", "danger", "betrayal", "unanswered_question", "arrival")

IDEAS = {
    "tech_mystery": [
        "a server log vanishes the night before a big launch, and so does the engineer who kept it",
        "a smart doorbell records a visitor nobody in the house remembers letting in",
        "an inventor disappears and leaves one locked phone that only opens for her voice",
        "a delivery robot keeps taking the same wrong turn to an empty warehouse",
        "a voice message from a dead founder tells the team to stop the update",
        "a hidden server room is found behind the wall of a small repair shop",
        "the city's traffic lights spell out a message at three in the morning",
        "a student's homework app starts answering questions nobody asked yet",
        "a password nobody should know is typed into the lab computer every night at midnight",
        "a game tester finds a level that was never in the game's code",
    ],
    "drama": [
        "a stranger returns to the village claiming the old mill belongs to him",
        "two sisters inherit a house and only one of them knows what is in the cellar",
        "a baker's secret recipe is stolen the week of the town contest",
        "a lighthouse keeper sees a lantern on the island everyone says is empty",
        "a boy finds his late grandfather's letters addressed to a woman nobody has heard of",
        "a rival family's son saves the life of the man who ruined his father",
        "a ghost is said to walk the school corridor on the night of the exams",
        "a village well runs dry the day a newcomer opens a water shop",
        "a famous painter's apprentice is accused of signing his master's last painting",
        "a wedding is stopped by a letter that arrives forty years late",
    ],
}

BIBLE_SCHEMA = {
    "type": "OBJECT",
    "required": ["title", "genre", "logline", "parts", "secret", "twists", "characters", "part_plan", "ending"],
    "properties": {
        "title": {"type": "STRING"}, "genre": {"type": "STRING"}, "logline": {"type": "STRING"},
        "parts": {"type": "INTEGER"},
        "secret": {"type": "OBJECT", "required": ["what", "who_knows", "who_hides", "why", "reveal_part"], "properties": {
            "what": {"type": "STRING"}, "who_knows": {"type": "STRING"}, "who_hides": {"type": "STRING"},
            "why": {"type": "STRING"}, "reveal_part": {"type": "INTEGER"}}},
        "twists": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["reveal", "reveal_part", "setup", "setup_part"],
                                              "properties": {"reveal": {"type": "STRING"}, "reveal_part": {"type": "INTEGER"},
                                                             "setup": {"type": "STRING"}, "setup_part": {"type": "INTEGER"}}}},
        "characters": {"type": "ARRAY", "items": {"type": "OBJECT",
                                                  "required": ["name", "species", "want", "flaw", "hides", "voice_style", "arc"],
                                                  "properties": {**{k: {"type": "STRING"} for k in (
                                                      "name", "species", "want", "flaw", "hides", "voice_style")},
                                                      "arc": {"type": "ARRAY", "items": {"type": "STRING"}}}}},
        "part_plan": {"type": "ARRAY", "items": {"type": "OBJECT",
                                                 "required": ["part", "events", "question", "cliffhanger", "cliff_kind", "answer_next"],
                                                 "properties": {"part": {"type": "INTEGER"}, **{k: {"type": "STRING"} for k in (
                                                     "events", "question", "cliffhanger", "cliff_kind", "answer_next")}}}},
        "ending": {"type": "STRING"},
    },
}

CRAFT = """Craft (this is what makes people wait for the next part):
- Open part 1 INSIDE the mystery: the first line is something strange happening, never "once upon a time".
- Every character HIDES something. The secret comes out through what characters do, drop, say by accident
  or refuse to say, never through the narrator explaining it.
- Each part raises the stakes once and turns once (a "but", a reveal, an arrival).
- A twist must be fair: its setup is planted, quietly, in an EARLIER part, so a rewatch shows it was there.
- Cliffhangers are honest: the next part answers them in its first scene. Never "it was a dream" or "it was nothing".
- At least one character visibly changes: who they are in part 1 is not who they are in the finale.
- The narrator is a cinematic storyteller: low, measured, dry, a little ominous. No morals, no lessons preached.
- Dialogue carries the scenes; about 1 narrator line in 3.
- Safe for a 13+ audience: peril, threats, betrayal, spooky ghosts and mild danger are fine; no gore, no sexual
  content, no self-harm, no slurs.
- Use invented names only: invented people, companies, apps, labs, villages and cities. Never a real person,
  real company, real product or real event."""

GENRE_NOTES = {
    "tech_mystery": ("Genre: tech mystery. The technology is the device of the plot: a deleted log, a cloned voice "
                     "message, a locked phone, a hidden server room, a robot that remembers. Keep the tech plausible "
                     "and simple enough for a phone screen."),
    "drama": ("Genre: drama. Villages, families, old houses, inheritances, rivals, a stranger who arrives, letters "
              "that come too late, ghosts kept spooky and never gory. Emotions run high; people want, lie and forgive."),
}


def bible_prompt(genre, idea, parts):
    return (f"You run the writers' room for an animated serial told in {parts} parts, each a 60-100 second vertical "
            f"Short that ends on a cliffhanger so viewers subscribe for the next part.\n{CRAFT}\n{GENRE_NOTES[genre]}\n\n"
            f"Plan a {parts} parts season ({genre}) about: {idea}\n"
            "Return the season bible: a title under 6 words, genre, a curiosity-first logline under 12 words, parts, "
            "the central secret (what, who knows it, who hides it and why, the part it is revealed in: the last or the "
            "second-to-last), at least 2 twists (each with its reveal part and the EARLIER part where its setup is "
            "planted), 2-4 characters (name, species, want, flaw, what they hide, voice style, and an arc with one entry "
            "per part), a part_plan entry per part (events, the question it opens, the exact cliffhanger line, "
            f"cliff_kind from {', '.join(CLIFF_KINDS)}, and how the next part answers it; the final part has an empty "
            "cliffhanger and answer_next), and the ending.")


def check_bible(bible):
    """Problems that would break the season (empty list = fine)."""
    problems = []
    parts = bible.get("parts")
    if bible.get("genre") not in GENRES:
        problems.append(f"genre must be one of {', '.join(GENRES)}")
    if not isinstance(parts, int) or not PARTS_RANGE[0] <= parts <= PARTS_RANGE[1]:
        problems.append(f"parts must be {PARTS_RANGE[0]}-{PARTS_RANGE[1]}")
        return problems
    secret = bible.get("secret") or {}
    if secret.get("reveal_part") not in (parts - 1, parts):
        problems.append(f"the secret must be revealed in part {parts - 1} or {parts}, not {secret.get('reveal_part')}")
    twists = bible.get("twists") or []
    if len(twists) < 2:
        problems.append("a season needs at least 2 twists")
    for tw in twists:
        setup, reveal = tw.get("setup_part"), tw.get("reveal_part")
        if not (isinstance(setup, int) and isinstance(reveal, int) and 1 <= setup < reveal <= parts):
            problems.append(f"twist '{tw.get('reveal', '')}' needs its setup in an earlier part than its reveal "
                            f"(setup part {setup}, reveal part {reveal})")
    plan = bible.get("part_plan") or []
    if len(plan) != parts:
        problems.append(f"part_plan needs exactly {parts} entries, one per part")
    for i, entry in enumerate(plan[:parts], 1):
        if i < parts and not str(entry.get("cliffhanger", "")).strip():
            problems.append(f"part {i} needs a cliffhanger line")
        if i < parts and not str(entry.get("answer_next", "")).strip():
            problems.append(f"part {i} needs answer_next (how part {i + 1} answers the cliffhanger)")
    characters = bible.get("characters") or []
    if not characters:
        problems.append("a season needs characters")
    elif not any(len(c.get("arc") or []) >= 2 and str(c["arc"][0]).strip().lower() != str(c["arc"][-1]).strip().lower()
                 for c in characters):
        problems.append("at least one character's arc must change between the first and the last part")
    return problems
