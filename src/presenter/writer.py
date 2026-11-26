"""Write presenter scripts for every niche with Gemini (needs GEMINI_API_KEY).

    python -m src.presenter.writer <niche> [--topic "..."] [--long] [--notes notes.txt] [--count 3]
    python -m src.presenter.writer --list

--notes feeds your own source text (e.g. a One Piece chapter summary you checked) so new-chapter
and spoiler videos are written from facts you supplied, not from the model's memory.
Scripts land in assets/presenter/scripts/ and render with src.presenter.make.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from src import shorts_playbook
from src.common import ASSETS, load_config, log, slugify
from src.presenter.sets import STYLES

SCRIPTS = ASSETS / "presenter" / "scripts"

NICHES = {
    "conspiracy": dict(bg="conspiracy", chip="Conspiracy Check", alt=["mystery"],
        angle="A famous conspiracy theory, checked against the public record. Say what people claim, "
              "then what the records show, then a clear verdict (myth / true / unproven)."),
    "banned_cartoons": dict(bg="banned", chip="Banned Episode", alt=["cinema", "neon"],
        angle="A real cartoon or anime episode that was banned, pulled or never aired. The scene, the "
              "date, who pulled it and why, and what happened after."),
    "cancelled_series": dict(bg="cinema", chip="Why It Stopped", alt=["studio"],
        angle="Why a well-known show was cancelled or stopped. Use reported reasons (ratings, costs, "
              "creator statements). Say 'reportedly' where sources disagree."),
    "mysteries": dict(bg="mystery", chip="Unsolved", alt=["conspiracy"],
        angle="A documented real-world mystery. Known facts first, then the main explanations, "
              "clearly marked as theories."),
    "anime_theories": dict(bg="anime", chip="Anime Theory", alt=["neon"],
        angle="A popular anime fan theory. Canon facts (with episode/chapter numbers) first, then the "
              "theory, clearly labelled as theory. No spoilers beyond what the title warns about."),
    "one_piece": dict(bg="grandline", chip="One Piece", alt=["anime"],
        angle="One Piece: chapters, arcs, episodes, spoilers or theories explained. Cite chapter or "
              "episode numbers. Put SPOILERS in the title if it covers chapters newer than the anime. "
              "Mark every theory as theory."),
    "movie_recs": dict(bg="cinema", chip="Watch This", alt=["studio"],
        angle="Movie recommendations around one mood or theme. For each: title, year, one-line hook "
              "with no spoilers, and who it is for."),
    "series_reviews": dict(bg="studio", chip="Review", alt=["cinema"],
        angle="An honest series review: premise without spoilers, what works, what doesn't, and a "
              "clear verdict out of 10."),
    "knowledge": dict(bg="neon", chip="Did You Know", alt=["studio"],
        angle="One surprising, verifiable fact explained clearly: the hook, the proof, why it matters."),
}

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "title": {"type": "STRING"},
        "thumb_text": {"type": "STRING"},
        "beats": {"type": "ARRAY", "items": {"type": "OBJECT", "properties": {
            "say": {"type": "STRING"},
            "bg": {"type": "STRING"},
            "card": {"type": "OBJECT", "properties": {
                "kicker": {"type": "STRING"}, "big": {"type": "STRING"}, "sub": {"type": "STRING"}}},
        }, "required": ["say"]}},
        "description": {"type": "STRING"},
        "tags": {"type": "ARRAY", "items": {"type": "STRING"}},
        "sources": {"type": "ARRAY", "items": {"type": "STRING"}},
        "pinned_comment": {"type": "STRING"},
    },
    "required": ["title", "beats", "description", "tags", "sources"],
}


def _prompt(niche: str, topic: str | None, long: bool, notes: str, avoid: list[str],
            outcome: dict | None = None) -> str:
    n = NICHES[niche]
    sets = ", ".join(STYLES)
    outcome = outcome or shorts_playbook.viewer_outcome(f"{niche}|{topic or ''}")
    if long:
        size = ("LONG-FORM video, 6 to 10 minutes: 900 to 1500 spoken words in 25 to 45 beats. Structure: "
                "cold-open hook (what is at stake for the viewer), a promise of the outcome the viewer will "
                "walk away with, then chapters. Open with an OLD WAY vs NEW WAY contrast when the topic allows "
                "(what most people think or do, then what actually works or is true). "
                "Every 60 to 90 seconds open a new question or a 'but' turn so viewers keep watching. "
                "Each chapter ends on what the viewer gains from it. "
                "End with a clear payoff, then one line asking for a comment and subscribe.")
    else:
        size = ("YOUTUBE SHORT, 35 to 55 seconds: 90 to 140 spoken words in 5 to 7 beats. Beat 1 is the hook: "
                "under 14 words, a number, a twist or a bold claim the video then proves. Last beat asks one "
                "specific question for comments. No 'hey guys', no channel intro.")
    return f"""You write scripts for a face-cam YouTube creator who speaks to camera in English.
Niche: {niche}. Angle: {n['angle']}
Topic: {topic or 'pick one strong, specific topic that fits the niche'}
Format: {size}

Write like a person talking: short sentences, contractions, numbers spoken as words in "say"
(e.g. "nineteen ninety seven") but as digits on cards. One idea per beat.
{shorts_playbook.outcome_block(outcome)}
  For entertainment niches the outcome can also be the feeling the viewer leaves with (finally knowing
  the truth, being the friend who knows the real story), as long as it maps to the outcome above.

HARD RULES
- Only state facts that are in the public record and that you are confident of. If unsure, leave it out.
- Theories, rumours and opinions must be labelled ("the theory is", "fans think", "in my opinion").
- No invented quotes. No medical, legal or financial advice. Nothing hateful or defamatory about real people.
- Every factual beat should have a card: kicker (2-4 words, e.g. date or '#3'), big (1-4 words, the
  number or claim), sub (under 8 words). Plain Latin characters only on cards.
- "bg" per beat (optional) picks a set from: {sets}. Default set is {n['bg']}; switch to one of
  {n['alt']} for at most a few beats to mark a turn in the story.
- sources: 1 to 4 URLs (Wikipedia or official pages) that back the facts.
- title: under 60 characters, curiosity without lying. thumb_text: 3 to 6 punchy words.
- tags: 6 to 10 search phrases. description: 2 to 3 factual sentences.
{"- Already covered, do not repeat: " + "; ".join(avoid[-40:]) if avoid else ""}
{"SOURCE NOTES (the only facts you may use about recent events):" + chr(10) + notes if notes else ""}
"""


def write(niche: str, topic: str | None = None, long: bool = False, notes: str = "") -> Path:
    from src.script_gen import gemini_json
    if niche not in NICHES:
        raise SystemExit(f"unknown niche {niche}; choose from {', '.join(NICHES)}")
    SCRIPTS.mkdir(parents=True, exist_ok=True)
    avoid = []
    for p in SCRIPTS.glob("*.json"):
        try:
            avoid.append(json.loads(p.read_text(encoding="utf-8"))["title"])
        except Exception:  # noqa: BLE001
            pass
    outcome = shorts_playbook.viewer_outcome(f"{niche}|{topic or len(avoid)}")
    data = gemini_json(_prompt(niche, topic, long, notes, avoid, outcome), SCHEMA, load_config(),
                       temperature=0.8, timeout=120)
    data["viewer_outcome"] = outcome["name"]
    n = NICHES[niche]
    for b in data["beats"]:
        if b.get("bg") not in STYLES:
            b.pop("bg", None)
        if b.get("card") and not (b["card"].get("big") or "").strip():
            b.pop("card")
    data.update({"format": "long" if long else "short", "bg": n["bg"], "chip": n["chip"], "niche": niche})
    if long:
        data["speed"] = 1.2
    path = SCRIPTS / f"{slugify(data['title'], 60)}.json"
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    log(f"Script: {path}  ({len(data['beats'])} beats)")
    return path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("niche", nargs="?")
    ap.add_argument("--topic")
    ap.add_argument("--long", action="store_true")
    ap.add_argument("--notes", help="text file with source notes")
    ap.add_argument("--count", type=int, default=1)
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list or not a.niche:
        for k, v in NICHES.items():
            print(f"{k:18} set={v['bg']:11} {v['angle'][:70]}")
        return
    notes = Path(a.notes).read_text(encoding="utf-8") if a.notes else ""
    for _ in range(a.count):
        write(a.niche, a.topic, a.long, notes)


if __name__ == "__main__":
    main()
