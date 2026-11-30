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
import argparse
import datetime as dt
import json
import re
import shutil
import time
from pathlib import Path

from . import film, shorts_playbook
from .common import DATA, OUT, load_config, load_history, log, save_history, slugify

SERIALS = DATA / "serials"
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
- Plain spoken words a 12-year-old understands, no technical jargon (no "parameters", "buffers", "hex", "proxy",
  "protocols"): say "the camera", "the locked phone", "the deleted video". Short lines that sound like people talking.
- Every line earns its place: it reveals who someone is, raises a question, or moves the story. No filler description.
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
            "planted), 3-4 characters with clearly different personalities, at least one of them a robot or an animal "
            f"(species from: {', '.join(film.SPECIES)}; give each name, species, want, flaw, what they hide, voice style, "
            "and an arc with one entry per part), a part_plan entry per part (events, the question it opens, the exact cliffhanger line, "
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
    if not 3 <= len(characters) <= 4:
        problems.append(f"a season needs 3-4 characters, not {len(characters)}")
    if characters and not any(len(c.get("arc") or []) >= 2 and str(c["arc"][0]).strip().lower() != str(c["arc"][-1]).strip().lower()
                 for c in characters):
        problems.append("at least one character's arc must change between the first and the last part")
    return problems


# ───────────────────────── parts ─────────────────────────
PART_SIZE = {"seconds": "60-100", "scenes": "3 or 4", "beats": "12-20", "per_scene": "3-6"}
SCENES_RANGE, BEATS_RANGE = (3, 4), (12, 20)
RECAP_START, RECAP_MAX_WORDS = "last time", 14
FINAL_QUESTION = "Did you see the twist coming?"
SPEAKER_PREFIX = re.compile(r"^\s*([A-Za-z][\w .'-]{0,24}):\s+")  # "Vane: I had to..." -> the name is not spoken
QUESTION_WORDS = {"who", "what", "why", "how", "where", "when", "which", "whose", "is", "are", "was", "were", "do",
                  "does", "did", "can", "could", "will", "would", "should", "has", "have", "had"}
SERIAL_SCORES = ("hook", "secret", "twist", "cliffhanger", "characters", "stakes")
CRITIC_SCHEMA = {
    "type": "OBJECT",
    "required": [*SERIAL_SCORES, "notes"],
    "properties": {**{k: {"type": "INTEGER"} for k in SERIAL_SCORES}, "notes": {"type": "ARRAY", "items": {"type": "STRING"}}},
}


def end_card(n, total, question):
    """Closing card for part n: label, call to action and the line the narrator reads over it (story `moral`)."""
    if n < total:
        return {"end_label": "TO BE CONTINUED", "cta": f"PART {n + 1} TOMORROW · FOLLOW SO YOU DON'T MISS IT",
                "moral": f"{question} Part {n + 1}, tomorrow."}
    return {"end_label": "THE END", "cta": "A NEW STORY STARTS TOMORROW", "moral": question}


def _lines(story):
    return [f"{b['who']}: {b['text']}" for s in story["scenes"] for b in s["beats"]]


def part_prompt(bible, n, previous):
    """Everything the writer needs for part n: craft, format rules, the bible, earlier parts and this part's plan."""
    total = bible["parts"]
    plan = bible["part_plan"][n - 1]
    earlier = []
    for k, story in enumerate(previous, 1):
        if k == len(previous):
            earlier.append(f"Part {k} (full script, continue from here):\n" + "\n".join(_lines(story)))
        else:
            labels = " / ".join(s.get("label", "") for s in story["scenes"])
            earlier.append(f"Part {k}: {labels}. Last line: {story['scenes'][-1]['beats'][-1]['text']}")
    cast_rule = ("Create the cast from the bible's characters." if not previous else
                 "Use EXACTLY this cast (same ids, names, species, voices, outfits); no new characters:\n"
                 + json.dumps(previous[0]["cast"], ensure_ascii=False))
    ended_on = previous[-1]["scenes"][-1]["beats"][-1]["text"] if previous else ""
    opening = ("The first line is the hook: something strange is already happening." if n == 1 else
               f"Part {n - 1} ended on: \"{ended_on}\". The FIRST beat is the narrator's recap of exactly that moment, "
               f"starting with \"Last time\", at most {RECAP_MAX_WORDS} words, inventing nothing that did not happen. "
               "The first scene then answers that cliffhanger.")
    closing = (f"The LAST beat is the cliffhanger line (close to: \"{plan['cliffhanger']}\"). It is a real question "
               "(a character's spoken question, or the narrator asking who/what/why...) and ends with a question mark, "
               "or it is a narrator line starting with \"But\". Never add a question mark to a plain statement. Do not resolve it. Count your beats: 12-20 beats in total, "
               "at least 3 per scene." if n < total else
               "This is the finale: reveal the secret, pay off every twist and show how each character changed. "
               "The last line lands the ending. Count your beats: 12-20 beats in total, at least 3 per scene.")
    return (f"Write part {n} of {total} of the animated serial \"{bible['title']}\" as a vertical film "
            f"(about {PART_SIZE['seconds']} seconds spoken).\n{CRAFT}\n{GENRE_NOTES[bible['genre']]}\n\n"
            f"Rules:\n{film.format_rules(PART_SIZE, 4)}\n"
            f"- Title: \"{bible['title']}\". Logline: \"{bible['logline']}\". Write `moral` as an empty string; code fills it.\n"
            "- Each scene label is a 2-4 word chapter title in capitals (like THE LOCKED DOOR). Pick bg, time and "
            "weather for mood: night, storm, rain and lightning for tension.\n"
            "- Lines are spoken aloud: never start a line with the speaker's name.\n"
            f"- {opening}\n- {closing}\n- {cast_rule}\n"
            f"- Plant the setups and pay off the reveals this part owns in the bible.\n\n"
            f"Season bible:\n{json.dumps(bible, ensure_ascii=False)}\n\n"
            + ("Earlier parts:\n" + "\n".join(earlier) + "\n\n" if earlier else "")
            + f"This part's plan:\n{json.dumps(plan, ensure_ascii=False)}")


def _remap(story, ids):
    """Point every stage entry, speaker, reaction and move at season cast ids (unknown speakers -> narrator)."""
    for s in story.get("scenes", []):
        s["stage"] = [dict(x, id=ids[x["id"]]) for x in s.get("stage", []) if x.get("id") in ids]
        for b in s.get("beats", []):
            if b.get("who") != "narrator":
                b["who"] = ids.get(b.get("who"), "narrator")
            if b.get("react"):
                b["react"] = {ids[k]: v for k, v in b["react"].items() if k in ids}
            if b.get("move"):
                b["move"] = {ids[k]: v for k, v in film.moves_of(b).items() if k in ids}


def normalize_part(data, bible, n, slug, tint, cast):
    """A model draft -> a renderable part: season cast forced (n > 1), serial fields and end card filled in."""
    story = film._from_model(data)
    if cast:
        by_name = {c["name"].strip().lower(): cid for cid, c in cast.items()}
        ids = {cid: cid for cid in cast}
        for cid, c in story.get("cast", {}).items():
            if cid not in ids and str(c.get("name", "")).strip().lower() in by_name:
                ids[cid] = by_name[str(c["name"]).strip().lower()]
        _remap(story, ids)
        story["cast"] = json.loads(json.dumps(cast))
    names = {"narrator"} | {cid.lower() for cid in story.get("cast", {})} | \
        {str(c.get("name", "")).strip().lower() for c in story.get("cast", {}).values()}
    for s in story.get("scenes", []):
        s["label"] = str(s.get("label", "")).strip().upper()[:28]
        for b in s.get("beats", []):
            prefix = SPEAKER_PREFIX.match(b.get("text", ""))
            if prefix and prefix.group(1).strip().lower() in names:
                b["text"] = b["text"][prefix.end():]
    total = bible["parts"]
    question = part_question(story, bible, n)
    story.update(name=f"{slug}-part-{n}", title=bible["title"], logline=bible["logline"], series=f"PART {n} OF {total}",
                 freeze=n < total, grade="drama", tint=tint, audience="general", theme=bible["genre"].replace("_", " "),
                 serial={"season": slug, "part": n, "of": total, "genre": bible["genre"]}, **end_card(n, total, question))
    story.pop("look", None)
    return _drop_colliding_moves(film.repair(story))


def part_question(story, bible, n):
    """The question a part leaves hanging: its written cliffhanger when that is a question (without a leading
    But/So/And), else the planned one. The finale asks FINAL_QUESTION."""
    total = bible["parts"]
    if n >= total:
        return FINAL_QUESTION
    beats = [b for s in story.get("scenes", []) for b in s.get("beats", [])]
    last = beats[-1].get("text", "").strip() if beats else ""
    if last.endswith("?"):
        last = re.sub(r"^(but|so|and)\s+", "", last, flags=re.I)
        return last[:1].upper() + last[1:]
    return bible["part_plan"][n - 1]["question"]


def _drop_colliding_moves(story):
    """Remove moves that would put two characters on one slot (a common model slip the renderer rejects)."""
    for _ in range(50):
        clash = None
        for i, rows in enumerate(film.blocking(story)):
            for j, (_, to) in enumerate(rows):
                taken = [v for v in to.values() if v != "off"]
                if len(taken) != len(set(taken)):
                    clash = (i, j, {v for v in taken if taken.count(v) > 1})
                    break
            if clash:
                break
        if not clash:
            return story
        i, j, slots = clash
        beat = story["scenes"][i]["beats"][j]
        moves = film.moves_of(beat)
        kept = {cid: to for cid, to in moves.items() if to not in slots}
        if kept == moves:  # the clash comes from staging, not a move: leave it to validation
            return story
        if kept:
            beat["move"] = kept
        else:
            beat.pop("move", None)
    return story


def check_part(story, n, total):
    """Problems with a part (empty list = fine): renderer rules, size, recap and cliffhanger."""
    problems = []
    try:
        film.validate(story)
    except ValueError as error:
        problems += [line.strip(" -") for line in str(error).splitlines()[1:]]
    scenes = story.get("scenes") or []
    beats = [b for s in scenes for b in s.get("beats") or []]
    if not SCENES_RANGE[0] <= len(scenes) <= SCENES_RANGE[1]:
        problems.append(f"a part needs {SCENES_RANGE[0]}-{SCENES_RANGE[1]} scenes, not {len(scenes)}")
    if not BEATS_RANGE[0] <= len(beats) <= BEATS_RANGE[1]:
        problems.append(f"a part needs {BEATS_RANGE[0]}-{BEATS_RANGE[1]} beats in total, not {len(beats)}")
    if beats and n > 1:
        first = beats[0]
        if first.get("who") != "narrator" or not first.get("text", "").lower().startswith(RECAP_START) \
                or len(first["text"].split()) > RECAP_MAX_WORDS:
            problems.append(f"the first beat must be the narrator's recap starting with \"Last time\", "
                            f"at most {RECAP_MAX_WORDS} words")
    if beats and n < total and not is_cliffhanger(beats[-1]):
        problems.append("the last beat must be a cliffhanger that leaves a question open: a real question (spoken, or "
                        "the narrator asking who/what/why...) or a narrator line starting with 'But'; never a statement "
                        "with a question mark added")
    return problems


def is_cliffhanger(beat):
    """The playbook's open-ending test, plus: a narrator line ending in '?' must be phrased as a question."""
    text = beat.get("text", "").strip()
    if not shorts_playbook.ending_is_cliffhanger([text]):
        return False
    if text.endswith("?") and beat.get("who") == "narrator" and not text.lower().startswith("but"):
        return any(w in QUESTION_WORDS for w in re.findall(r"[a-z']+", text.lower())[:3])
    return True


def critic_prompt(story, bible):
    return ("You are a tough head writer on an animated mystery serial. Score this part 1-10 on: hook (first two lines), "
            "secret (is the secret felt but hidden, discovered through actions), twist (surprising AND fair, set up "
            "earlier), cliffhanger (would you subscribe to see the next part?), characters (distinct voices, something "
            "hidden, visible change), stakes (rise once, turn once). Then give at most 8 concrete notes, each naming the "
            "scene and beat and the exact fix or replacement line.\n\nSeason bible:\n"
            + json.dumps(bible, ensure_ascii=False)[:12000] + "\n\nPart:\n" + json.dumps(story, ensure_ascii=False)[:30000])


QUOTA_WAITS = (30, 60, 120)  # seconds to wait out free-tier rate limits before giving up on a call


def _patient(call, sleep=time.sleep):
    """Retry `call` after a pause when every Gemini model is rate limited (HTTP 429); other errors pass through."""
    def wrapped(prompt):
        for wait in (*QUOTA_WAITS, None):
            try:
                return call(prompt)
            except RuntimeError as error:
                busy = "429" in str(error) or "model not available" in str(error)  # last fallback missing, others limited
                if wait is None or not busy:
                    raise
                log(f"  Gemini rate limited; waiting {wait}s")
                sleep(wait)
    return wrapped


def _gemini(schema, cfg, temperature, timeout):
    from .script_gen import gemini_json
    return _patient(lambda prompt: gemini_json(prompt, schema, cfg, temperature=temperature, timeout=timeout))


def _unique_slug(title, root):
    base = slugify(title) or "season"
    slug, k = base, 2
    while (root / slug).exists() or (root / f"{slug}.tmp").exists():
        slug, k = f"{base}-{k}", k + 1
    return slug


def _plan_season(genre, idea, parts, room, attempts):
    prompt = bible_prompt(genre, idea, parts)
    problems = []
    for attempt in range(1, attempts + 1):
        bible = dict(room(prompt), genre=genre, parts=parts)
        problems = check_bible(bible)
        if not problems:
            log(f"Season bible: {bible['title']} ({genre}, {parts} parts)")
            return bible
        log(f"Season bible draft {attempt} needs fixes")
        prompt = (bible_prompt(genre, idea, parts) + "\n\nYour previous bible had these problems:\n- "
                  + "\n- ".join(problems) + "\n\nPrevious bible:\n" + json.dumps(bible, ensure_ascii=False)
                  + "\n\nReturn the corrected full bible.")
    raise ValueError("Season bible is not valid:\n - " + "\n - ".join(problems))


def _write_part(bible, n, previous, slug, tint, ask, critic, attempts):
    total = bible["parts"]
    cast = previous[0]["cast"] if previous else None
    base = part_prompt(bible, n, previous)

    def draft(prompt):
        story, problems = None, []
        for attempt in range(1, attempts + 1):
            story = normalize_part(ask(prompt), bible, n, slug, tint, cast)
            problems = check_part(story, n, total)
            if not problems:
                return story, []
            log(f"Part {n} draft {attempt} needs fixes: {'; '.join(problems[:3])}")
            prompt = (f"{base}\n\nYour previous draft had these problems:\n- " + "\n- ".join(problems)
                      + f"\n\nPrevious draft:\n{json.dumps(story, ensure_ascii=False)[:40000]}\n\nReturn the corrected full part.")
        return story, problems

    story, problems = draft(base)
    if problems:
        raise ValueError(f"Part {n} is not valid:\n - " + "\n - ".join(problems))
    review = None
    if critic:
        try:
            review = critic(critic_prompt(story, bible))
        except Exception as e:  # noqa: BLE001  a missing review weakens the part but should not stop the season
            log(f"Part {n} critique skipped: {e}")
    if review:
        scores = {k: int(review.get(k) or 0) for k in SERIAL_SCORES}
        log(f"Part {n} scores: " + ", ".join(f"{k} {v}" for k, v in scores.items()))
        if min(scores.values()) < film.CRITIC_PASS:
            notes = "\n".join(f"- {x}" for x in review.get("notes", []))
            try:
                better, problems = draft(f"{base}\n\nA head writer scored your draft {scores}. Apply every note:\n{notes}\n\n"
                                         f"Draft:\n{json.dumps(story, ensure_ascii=False)[:40000]}\n\n"
                                         "Return the full improved part: sharper secret, fairer twist, stronger cliffhanger, same rules.")
            except Exception as e:  # noqa: BLE001  the punch-up is optional: a failed call keeps the checked first draft
                log(f"Part {n} punch-up skipped: {e}")
                better, problems = None, ["punch-up call failed"]
            if problems:
                log(f"Part {n} punch-up failed checks; keeping the first draft")
            else:
                story = better
        story["review"] = {"scores": scores, "notes": review.get("notes", [])}
    return story


def write_season(genre, idea, cfg, parts=PARTS_DEFAULT, room=None, ask=None, critic=None, root=SERIALS, attempts=3,
                 tint=None):
    """Plan a season bible, then write every part in order. Files are written only when every part is valid
    (built in <slug>.tmp/, then renamed), so a failed run leaves no half season behind. Returns the season folder.
    With an injected `ask`, the bible and critique passes use `room` / `critic` only when they are injected too."""
    if genre not in GENRES:
        raise ValueError(f"genre must be one of {', '.join(GENRES)}")
    if ask is None:
        ask = _gemini(film.STORY_SCHEMA, cfg, .95, 90)
        room = room or _gemini(BIBLE_SCHEMA, cfg, 1.0, 120)
        critic = critic or _gemini(CRITIC_SCHEMA, cfg, .3, 90)
    if room is None:
        raise ValueError("write_season needs a bible writer (room)")
    tint = tint or next(iter(TINTS.values()))
    bible = _plan_season(genre, idea, parts, room, attempts)
    slug = _unique_slug(bible["title"], root)
    stories = []
    for n in range(1, parts + 1):
        stories.append(_write_part(bible, n, stories, slug, tint, ask, critic, attempts))
    root.mkdir(parents=True, exist_ok=True)
    pending = root / f"{slug}.tmp"
    try:
        pending.mkdir()
        entries = []
        for n, story in enumerate(stories, 1):
            (pending / f"part-{n}.json").write_text(json.dumps(story, indent=2, ensure_ascii=False), encoding="utf-8")
            entries.append({"n": n, "file": f"part-{n}.json"})
        season = {"slug": slug, "title": bible["title"], "genre": genre, "tint": tint, "idea": idea,
                  "created": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "bible": bible,
                  "parts": entries}
        (pending / "season.json").write_text(json.dumps(season, indent=2, ensure_ascii=False), encoding="utf-8")
        pending.rename(root / slug)
    except BaseException:
        shutil.rmtree(pending, ignore_errors=True)
        raise
    log(f"Season written: {root / slug}")
    return root / slug


# ───────────────────────── seasons and posting ─────────────────────────
TITLE_MAX = 60
HASHTAGS = {"tech_mystery": "#shorts #mystery #techpoptales", "drama": "#shorts #story #techpoptales"}
CATEGORY_FILM = "1"  # YouTube "Film & Animation": serials are stories, not education


def load_seasons(root=SERIALS):
    """Every written season, oldest first (unfinished .tmp folders are ignored)."""
    seasons = []
    for f in sorted(root.glob("*/season.json")) if root.exists() else []:
        if not f.parent.name.endswith(".tmp"):
            seasons.append(json.loads(f.read_text(encoding="utf-8")))
    return sorted(seasons, key=lambda s: (s.get("created", ""), s["slug"]))


def save_season(season, root=SERIALS):
    target = root / season["slug"] / "season.json"
    pending = target.with_suffix(".tmp")
    pending.write_text(json.dumps(season, indent=2, ensure_ascii=False), encoding="utf-8")
    pending.replace(target)


def active_season(seasons):
    return next((s for s in seasons if any(not p.get("video_id") for p in s["parts"])), None)


def next_genre(seasons):
    if not seasons:
        return GENRES[0]
    return GENRES[(GENRES.index(seasons[-1]["genre"]) + 1) % len(GENRES)]


def next_tint(seasons):
    tints = list(TINTS.values())
    if not seasons or seasons[-1].get("tint") not in tints:
        return tints[0]
    return tints[(tints.index(seasons[-1]["tint"]) + 1) % len(tints)]


def next_idea(genre, seasons):
    used = {s.get("idea") for s in seasons}
    ideas = IDEAS[genre]
    return next((i for i in ideas if i not in used), ideas[len(seasons) % len(ideas)])


def _title(season_title, n, total):
    suffix = " | Final Part" if n >= total else f" | Part {n}"
    room = TITLE_MAX - len(suffix)
    title = season_title.strip()
    if len(title) > room:
        title = title[:room + 1].rsplit(" ", 1)[0].rstrip(" ,:;-") if " " in title[:room + 1] else title[:room]
    return title + suffix


def metadata(season, story, n, links):
    """Upload metadata for part n. `links` are the URLs of parts 1..n-1 (None where unknown)."""
    total = len(season["parts"])
    genre = season["genre"]
    lines = [story["logline"]]
    if n > 1 and links and links[0]:
        lines.append(f"Part 1: {links[0]}")
    if n > 2 and len(links) >= n - 1 and links[n - 2]:
        lines.append(f"Previous part: {links[n - 2]}")
    question = part_question(story, {**season["bible"], "parts": total}, n)
    lines += [f"{question} Tell us in the comments.", film.DISCLOSURE, HASHTAGS[genre]]
    tags = ["animated story", "mystery" if genre == "tech_mystery" else "drama", "story time", "cliffhanger",
            "animation", "techpoptales", season["title"].lower()] + \
        [t.strip() for t in str(story.get("theme", "")).split(",") if t.strip()]
    return {"title": _title(season["title"], n, total), "description": "\n\n".join(lines),
            "tags": list(dict.fromkeys(tags))[:12], "ai_disclosure": film.DISCLOSURE, "pinned_comment": question,
            "serial": {"season": season["slug"], "part": n, "of": total, "genre": genre}}


def work_dir(slug, n, work_root=OUT):
    """Render folder for one part (film.produce writes voices and frames into it, so it must exist)."""
    folder = work_root / f"work_serial_{slug}_{n}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def post_next(cfg, upload=False, writer=None, producer=None, uploader=None, root=SERIALS, workers=None, work_root=OUT):
    """Render (and with `upload`, post) the next part of the active season; start a new season when none is
    active. One part per call. A part marked pending_upload stops the run so it is never posted twice."""
    writer = writer or write_season
    producer = producer or (lambda story, work, look="world": film.produce(story, work, workers=workers, look=look))
    seasons = load_seasons(root)
    season = active_season(seasons)
    if season is None:
        genre = next_genre(seasons)
        idea = next_idea(genre, seasons)
        log(f"No active season; writing a {genre} season about: {idea}")
        folder = writer(genre, idea, cfg, root=root, tint=next_tint(seasons))
        season = json.loads((folder / "season.json").read_text(encoding="utf-8"))
    slug = season["slug"]
    entry = next(p for p in season["parts"] if not p.get("video_id"))
    n = entry["n"]
    if entry.get("pending_upload"):
        raise RuntimeError(f"Uncertain upload for {slug} part {n}; put its YouTube ID in season.json before retrying")
    story = film.load_story(root / slug / entry["file"])
    log(f"Serial: {season['title']} part {n} of {len(season['parts'])}")
    output, film_meta = producer(story, work_dir(slug, n, work_root), look="world")
    links = [f"https://youtu.be/{p['video_id']}" if p.get("video_id") else None for p in season["parts"][:n - 1]]
    meta = {**(film_meta or {}), **metadata(season, story, n, links)}
    sidecar = Path(output).with_suffix(".json")
    data = json.loads(sidecar.read_text(encoding="utf-8")) if sidecar.exists() else {"story": story}
    data["meta"] = meta
    sidecar.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    if not upload:
        log(f"Ready for review: {output}")
        return {"season": slug, "part": n, "output": str(output), "meta": meta}
    up_cfg = {**cfg, "upload": {**cfg.get("upload", {}), "contains_synthetic_media": True, "category_id": CATEGORY_FILM}}
    thumbnail = None
    if uploader is None:
        from . import upload as yt
        if not yt.credentials_present():
            raise RuntimeError("YouTube credentials missing (YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN)")
        uploader, thumbnail = yt.upload_video, yt.set_thumbnail
    entry["pending_upload"] = True  # persist intent before the external write
    save_season(season, root)
    video_id = uploader(output, meta, up_cfg)
    now = dt.datetime.now(dt.timezone.utc)
    entry.update(video_id=video_id, published_at=now.isoformat(timespec="seconds"))
    entry.pop("pending_upload", None)
    save_season(season, root)
    record = {"video_id": video_id, "date": now.date().isoformat(), "published_at": now.isoformat(timespec="seconds"),
              "publish_at": meta.get("publish_at"), "title": meta["title"],
              "topic": f"{season['title']} — Part {n}", "kind": "serial", "genre": season["genre"],
              "episode": {"series_id": slug, "part": n, "total_parts": len(season["parts"])}}
    hist = load_history()
    hist.setdefault("serials", []).append(record)
    save_history(hist)
    log(f"Serial part live: https://youtu.be/{video_id}")
    if thumbnail and meta.get("cover"):
        try:
            thumbnail(video_id, meta["cover"])
        except Exception as e:  # noqa: BLE001
            log(f"  custom thumbnail skipped: {e}")
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("season", nargs="?", help="season slug under data/serials (with --part)")
    parser.add_argument("--part", type=int, help="render this part of the season for review")
    parser.add_argument("--stills", action="store_true", help="only a contact sheet of key moments")
    parser.add_argument("--look", choices=("world", "flat"), default="world")
    parser.add_argument("--next", action="store_true", help="the next part of the active season (new season when none)")
    parser.add_argument("--upload", action="store_true", help="with --next: upload the part to YouTube")
    parser.add_argument("--write", action="store_true", help="plan and write a new season")
    parser.add_argument("--genre", choices=GENRES)
    parser.add_argument("--idea")
    parser.add_argument("--parts", type=int, default=PARTS_DEFAULT)
    parser.add_argument("--workers", type=int)
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    if args.list:
        for s in load_seasons():
            posted = sum(1 for p in s["parts"] if p.get("video_id"))
            print(f"{s['slug']:32} {s['genre']:13} {posted}/{len(s['parts'])} posted  {s['title']}")
        return
    if args.write:
        seasons = load_seasons()
        genre = args.genre or next_genre(seasons)
        write_season(genre, args.idea or next_idea(genre, seasons), load_config(), parts=args.parts, tint=next_tint(seasons))
        return
    if args.next:
        cfg = load_config()
        if args.upload:
            from . import cadence, learn
            history = load_history()
            if learn.refresh_stats(history):
                save_history(history)
            if not cadence.gate(history, cfg, log):
                log("No serial part this slot: the last Short still has the channel to itself.")
                return
        post_next(cfg, upload=args.upload, workers=args.workers)
        return
    if args.season and args.part:
        season = json.loads((SERIALS / args.season / "season.json").read_text(encoding="utf-8"))
        entry = next(p for p in season["parts"] if p["n"] == args.part)
        story = film.load_story(SERIALS / args.season / entry["file"])
        result, _ = film.produce(story, work_dir(args.season, args.part), still_only=args.stills,
                                 workers=args.workers, look=args.look)
        log(str(result))
        return
    parser.error("give --next, --write, --list or <season> --part N")


if __name__ == "__main__":
    main()
