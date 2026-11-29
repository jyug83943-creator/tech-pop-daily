"""Turn a winning Short into a 3-5 minute narrated explainer film (the watch-hours path).

Usage
  python -m src.deepdive                         # list the best Shorts that have no deep dive yet
  python -m src.deepdive --video-id V0YPJwiNDpg  # write the story for that Short (needs GEMINI_API_KEY)
  python -m src.deepdive --topic "Trojan Room coffee pot" --short-id ZtHJBBeitzI
  python -m src.deepdive --video-id ID --render  # also render the film into out/
  python -m src.deepdive --video-id ID --upload  # render, upload and write the Studio hand-off note

The story is written from the same Wikipedia article as the Short. Narrator only, the article is the single listed
source, and every number in the narration must appear in that article. The film uses the existing explainer look
(`film.py`). YouTube's API cannot set the "Related video" field, so the upload writes `out/deepdive_<name>.md` with the
manual Studio step that links the Short to the film.
"""
import argparse
import datetime as dt
import json
import re
from pathlib import Path

from . import film, script_gen
from .common import OUT, load_config, load_history, log, save_history, slugify

MIN_WORDS, MAX_WORDS = 450, 780  # about 3 to 5 minutes at the narrator's pace
MIN_SCENES, MAX_SCENES = 6, 10
GUIDE = {"name": "Guide", "color": "#c98a1e", "voice": "am_eric",
         "outfit": {"tunic": "#6f8fa8", "skin": "#e8b48c"}}
NARRATOR = {"voice": "am_michael", "speed": 1.08, "pitch": 0}

SCHEMA = {
    "type": "OBJECT",
    "required": ["title", "logline", "answer", "question", "theme", "scenes"],
    "properties": {
        "title": {"type": "STRING"}, "logline": {"type": "STRING"}, "answer": {"type": "STRING"},
        "question": {"type": "STRING"}, "theme": {"type": "STRING"},
        "scenes": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["label", "bg", "beats"], "properties": {
            "label": {"type": "STRING"}, "bg": {"type": "STRING"}, "place": {"type": "STRING"},
            "era": {"type": "STRING"}, "era_sub": {"type": "STRING"}, "tag": {"type": "STRING"},
            "beats": {"type": "ARRAY", "items": {"type": "OBJECT", "required": ["text"], "properties": {
                "text": {"type": "STRING"}, "emotion": {"type": "STRING"},
                "stat": {"type": "OBJECT", "properties": {"value": {"type": "STRING"}, "label": {"type": "STRING"}}}}}}}}},
    },
}

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


# ───────────────────────── choosing the Short ─────────────────────────
def views(video):
    try:
        return int((video.get("stats") or {}).get("views") or 0)
    except (TypeError, ValueError):
        return 0


def done_ids(history):
    return {d.get("short_id") for d in history.get("deepdives", [])}


def winners(history, top=5):
    """English Shorts with a measured view count and no deep dive yet, best first."""
    skip = done_ids(history)
    found = [v for v in history.get("videos", [])
             if v.get("video_id") and v.get("lang", "en") == "en" and v["video_id"] not in skip and views(v) > 0]
    return sorted(found, key=views, reverse=True)[:top]


def find_short(history, video_id):
    return next((v for v in history.get("videos", []) if v.get("video_id") == video_id), None)


# ───────────────────────── writing the story ─────────────────────────
def article_for(topic, cfg, source_url=""):
    """Wikipedia article behind the Short; the title in its url wins over the topic text."""
    match = re.search(r"/wiki/([^?#]+)", source_url or "")
    for title in ([match.group(1).replace("_", " ")] if match else []) + [topic]:
        art = script_gen.wiki_article(title, cfg)
        if art:
            return art
    raise RuntimeError(f"No usable Wikipedia article for {topic!r}; pass --topic with an exact article title")


def number_tokens(text):
    return {n.replace(",", "") for n in NUMBER.findall(text or "")}


def ungrounded(story, article_text):
    """Numbers the narration or stat cards use that the article never states."""
    known = number_tokens(article_text)
    said = set()
    for sc in story["scenes"]:
        for b in sc["beats"]:
            said |= number_tokens(b["text"]) | number_tokens((b.get("stat") or {}).get("value", ""))
    return sorted(said - known)


def word_count(story):
    return sum(len(b["text"].split()) for sc in story["scenes"] for b in sc["beats"])


def prompt(short, art):
    title = short.get("title", "").replace("#shorts", "").strip()
    return f"""Write a 3 to 5 minute narrated explainer film that expands a YouTube Short. The Short was titled "{title}" and
was a hit, so the film keeps its surprise and tells the whole story.

Use ONLY facts stated in this article. Never invent a quote, a number, a date or a name. Do not quote real people.
Article ({art['title']}):
{art['text']}

Rules
- {MIN_SCENES} to {MAX_SCENES} scenes, {MIN_WORDS} to {MAX_WORDS} spoken words in total, 3-5 beats per scene, each beat 8-30 plain words.
- Beat 1 is the Short's surprising fact, said in the first 3 seconds. No "today we look at".
- Open a new question or a "but" turn at least every 90 seconds (about every 225 words) so viewers keep watching.
- Close each scene on what it means for the viewer. The last scene answers the question and gives the answer in one sentence.
- Every number you use must appear in the article, written the same way. If the article gives no figure, use no figure.
- Scene fields: label (short caps title), bg one of {', '.join(film.BACKGROUNDS)}, place (up to 40 characters), era (a year, up to 10),
  era_sub (up to 24), tag only if a scene is guesswork: one of {', '.join(film.TAGS)}.
- A beat may carry stat {{value up to 10 characters, label up to 40}} for one key number per scene at most.
- emotion per beat, one of {', '.join(film.EMOTIONS)}.
- title under 70 characters, a curiosity-gap question or promise. logline one sentence. question: one opinion question for the pinned comment.
- theme: 3-6 comma-separated topic tags. answer: one sentence under 25 words."""


def to_story(data, short, art):
    """Model output -> film story: one silent guide on stage, narrator lines only, the article as the one source."""
    scenes = []
    for sc in data["scenes"]:
        beats = []
        for b in sc["beats"]:
            beat = {"who": "narrator", "text": b["text"].strip()}
            if b.get("emotion") in film.EMOTIONS:
                beat["react"] = {"guide": b["emotion"]}
            stat = b.get("stat") or {}
            if stat.get("value"):
                beat["stat"] = {"value": stat["value"], "label": stat.get("label", "")}
            beats.append(beat)
        scene = {"label": sc["label"].upper(), "bg": sc["bg"], "time": "day", "weather": "none", "transition": "fade",
                 "stage": [{"id": "guide", "slot": "center"}], "beats": beats}
        for k in ("place", "era", "era_sub"):
            if sc.get(k):
                scene[k] = sc[k]
        if sc.get("tag") in film.TAGS:
            scene["tag"] = sc["tag"]
        scenes.append(scene)
    return {"name": slugify("deepdive-" + short.get("topic", art["title"])), "format": "explainer", "length": "long",
            "title": data["title"][:100], "logline": data["logline"], "moral": data["answer"],
            "question": data["question"], "theme": data["theme"], "cast": {"guide": dict(GUIDE)},
            "narrator": dict(NARRATOR), "sources": [{"title": f"{art['title']} (Wikipedia)", "url": art["url"]}],
            "short_id": short.get("video_id"), "scenes": scenes}


def problems(story, art):
    found = []
    try:
        film.validate(story)
    except ValueError as e:
        found.append(str(e))
    n = len(story["scenes"])
    if not MIN_SCENES <= n <= MAX_SCENES:
        found.append(f"use {MIN_SCENES}-{MAX_SCENES} scenes, not {n}")
    words = word_count(story)
    if not MIN_WORDS <= words <= MAX_WORDS:
        found.append(f"narration is {words} words; it must be {MIN_WORDS}-{MAX_WORDS}")
    bad = ungrounded(story, art["text"])
    if bad:
        found.append("these numbers are not in the article, remove or replace them: " + ", ".join(bad))
    return found


def write_story(short, cfg, ask=None, attempts=3, folder=film.EXPLAINERS):
    """Draft, check, and feed every problem back to the model. Saves the story beside the other explainers."""
    art = article_for(short.get("topic", ""), cfg, short.get("source_url", ""))
    if ask is None:
        def ask(text):
            return script_gen.gemini_json(text, SCHEMA, cfg, temperature=0.8, timeout=150)
    base = prompt(short, art)
    text, found, story = base, [], None
    for attempt in range(1, attempts + 1):
        story = to_story(ask(text), short, art)
        found = problems(story, art)
        if not found:
            break
        log(f"Deep dive draft {attempt} needs fixes: {found[0].splitlines()[0][:90]}")
        text = (f"{base}\n\nYour previous draft had these problems:\n- " + "\n- ".join(found) +
                f"\n\nPrevious draft:\n{json.dumps(story['scenes'], ensure_ascii=False)[:30000]}\n\nReturn the corrected full film.")
    if found:
        raise ValueError("Deep dive failed checks after %d tries:\n- %s" % (attempts, "\n- ".join(found)))
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{story['name']}.json"
    path.write_text(json.dumps(story, indent=2, ensure_ascii=False), encoding="utf-8")
    log(f"Deep dive story: {path} ({word_count(story)} words, {len(story['scenes'])} scenes)")
    return path


# ───────────────────────── render, upload, hand-off ─────────────────────────
def link_back(meta, short_id):
    """Put the Short's link right after the logline so the film and the Short point at each other."""
    if short_id:
        head, _, rest = meta["description"].partition("\n\n")
        meta["description"] = f"{head}\n\nThe 60-second version: https://youtube.com/shorts/{short_id}\n\n{rest}"
    return meta


def handoff_note(story, record):
    sid, fid = story.get("short_id"), record.get("film_id")
    return (f"# Link the Short to its deep dive\n\nThe YouTube API cannot set this field, so do it once in Studio.\n\n"
            f"1. Studio > Content > open the Short https://youtube.com/shorts/{sid}\n"
            f"2. Related video > Select video > pick \"{story['title']}\" (https://youtu.be/{fid})\n"
            f"3. Save. Pin the film's comment: {story.get('question', '')}\n")


def run(story_path, upload=False):
    story = film.load_story(story_path)
    work = OUT / ("work_film_" + slugify(story["name"]))
    work.mkdir(parents=True, exist_ok=True)
    result, meta = film.produce(story, work, long_form=True, look=film.look_for(story))
    link_back(meta, story.get("short_id"))
    if not upload:
        log(f"Rendered, not uploaded: {result}")
        return result, None
    record = film.upload_film(story, result, meta, load_config())
    history = load_history()
    history.setdefault("deepdives", []).append({"short_id": story.get("short_id"), "name": story["name"],
                                                "film_id": record.get("film_id"), "date": dt.date.today().isoformat()})
    save_history(history)
    note = OUT / f"deepdive_{story['name']}.md"
    note.write_text(handoff_note(story, record), encoding="utf-8")
    log(f"Studio hand-off note: {note}")
    return result, record


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--video-id", help="YouTube id of a Short in data/history.json")
    ap.add_argument("--topic", help="Wikipedia article title, for a Short that is not in history")
    ap.add_argument("--short-id", help="YouTube id of that Short (with --topic)")
    ap.add_argument("--render", action="store_true", help="render the film after writing the story")
    ap.add_argument("--upload", action="store_true", help="render, upload and write the Studio hand-off note")
    args = ap.parse_args()
    history = load_history()
    if args.topic:
        short = {"topic": args.topic, "title": args.topic, "video_id": args.short_id}
    elif args.video_id:
        short = find_short(history, args.video_id)
        if not short:
            ap.error(f"{args.video_id} is not in data/history.json; use --topic and --short-id")
    else:
        best = winners(history)
        if not best:
            print("No Short has a measured view count yet. Pass --video-id or --topic.")
        for v in best:
            print(f"{v['video_id']}  {views(v):>6} views  {v.get('topic', '')}")
        return
    path = write_story(short, load_config())
    if args.render or args.upload:
        run(path, upload=args.upload)


if __name__ == "__main__":
    main()
