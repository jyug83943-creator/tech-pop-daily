"""Teaser Shorts cut from a long Tech Pop Tales episode.

A long episode is already vertical 1080x1920, so a teaser is a straight cut at line boundaries: the opening hook and the
peak scene (the twist or the low point, never the ending). Each ends on a "full episode on the channel" card and is
uploaded as a scheduled Short whose description links to the episode.
"""
import datetime as dt
from pathlib import Path

from .common import ROOT, log, run

MAX_TEASER = 58.0      # stay well inside the Shorts limit
MIN_TEASER = 18.0
CARD = 2.6             # seconds of end card
PEAK_LABELS = ("THE TWIST", "IT GETS WORSE", "ROCK BOTTOM", "FIRST TROUBLE", "THE TROUBLE", "THE PLAN")
SPOILER_LABELS = ("THE FIX", "HAPPILY EVER AFTER", "THE LESSON", "THE CHANGE")
FONT = "assets/fonts/Poppins-Black.ttf"
POST_HOUR_UTC = 9.5    # 15:00 IST, between the daily Shorts slots


def timeline(spec):
    """Scene windows in seconds from a film spec: label, start, end and the end of every line."""
    fps = spec["fps"]
    return [{"label": s["label"], "a": s["a"] / fps, "b": s["b"] / fps, "ends": [bt["b"] / fps for bt in s["beats"]]}
            for s in spec["scenes"]]


def _window(scenes, start_index, start):
    """Longest run of whole lines from `start` that fits MAX_TEASER, staying out of spoiler scenes."""
    end = None
    for sc in scenes[start_index:]:
        if sc["label"].upper() in SPOILER_LABELS:
            break
        for e in sc["ends"]:
            if e - start + CARD > MAX_TEASER:
                return (start, end) if end else None
            end = e
    return (start, end) if end else None


def pick_windows(scenes):
    """Up to two (label, start, end) teasers: the hook from 0s, then the peak scene."""
    out = []
    hook = _window(scenes, 0, 0.0)
    if hook and hook[1] - hook[0] >= MIN_TEASER:
        out.append(("hook", *hook))
    labels = [s["label"].upper() for s in scenes]
    peak_i = next((labels.index(lb) for lb in PEAK_LABELS if lb in labels), len(scenes) // 2)
    if hook and scenes[peak_i]["a"] < hook[1]:  # the hook already covers it: take the next scene instead
        peak_i = next((i for i, s in enumerate(scenes) if s["a"] >= hook[1]), None)
    if peak_i is not None and peak_i < len(scenes):
        peak = _window(scenes, peak_i, scenes[peak_i]["a"])
        if peak and peak[1] - peak[0] >= MIN_TEASER:
            out.append((scenes[peak_i]["label"].title(), *peak))
    return out


def _esc(text):
    return text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "’").replace("%", "\\%")


def cut(film, start, end, target, line="FULL EPISODE ON THE CHANNEL"):
    """Re-encode [start, end] plus a CARD-second freeze with a call-to-action card; audio fades under the card."""
    length = end - start
    card_at = length
    vf = (f"tpad=stop_mode=clone:stop_duration={CARD},"
          f"drawbox=y=ih*0.40:w=iw:h=ih*0.20:color=0x241726@0.88:t=fill:enable='gte(t,{card_at:.2f})',"
          f"drawtext=fontfile={FONT}:text='{_esc(line)}':fontcolor=white:fontsize=64:x=(w-tw)/2:y=h*0.465:"
          f"enable='gte(t,{card_at:.2f})',"
          f"drawtext=fontfile={FONT}:text='{_esc('Watch it now')}':fontcolor=0xffd28a:fontsize=48:x=(w-tw)/2:y=h*0.525:"
          f"enable='gte(t,{card_at:.2f})',format=yuv420p")
    af = f"afade=t=out:st={max(0.0, length - 0.35):.2f}:d=0.35,apad=pad_dur={CARD}"
    run(["ffmpeg", "-y", "-v", "error", "-ss", f"{start:.3f}", "-i", str(film), "-t", f"{length:.3f}",
         "-vf", vf, "-af", af, "-t", f"{length + CARD:.3f}", "-c:v", "libx264", "-preset", "medium", "-crf", "18",
         "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(target)], cwd=ROOT)
    return target


def make(story, film, spec):
    """Cut the teasers next to the film. Returns [{"label", "path", "start", "end"}]."""
    film = Path(film)
    made = []
    for n, (label, a, b) in enumerate(pick_windows(timeline(spec)), 1):
        target = film.with_name(f"{film.stem}_teaser{n}.mp4")
        cut(film, a, b, target)
        made.append({"label": label, "path": str(target), "start": round(a, 2), "end": round(b, 2)})
        log(f"Teaser {n} ({label}, {b - a:.0f}s): {target}")
    return made


def metadata(story, teaser, film_id, n, disclosure):
    label = "" if teaser["label"] == "hook" else f" | {teaser['label']}"
    title = f"{story['title']}{label}"[:70]
    link = f"https://youtu.be/{film_id}"
    return {
        "title": title,
        "description": f"{story['logline']}\n\nFull episode: {link}\n\nThe moral: {story['moral']}\n\n{disclosure}\n"
                       "#animation #cartoon #story",
        "tags": ["cartoon", "animation", "animated story", "moral story", "shorts"],
        "pinned_comment": f"Full episode here: {link}",
    }


def publish_slots(count, today=None):
    """One teaser per day from tomorrow, at POST_HOUR_UTC (RFC 3339)."""
    today = today or dt.datetime.now(dt.timezone.utc).date()
    h, m = int(POST_HOUR_UTC), int(POST_HOUR_UTC % 1 * 60)
    return [dt.datetime(today.year, today.month, today.day, h, m, tzinfo=dt.timezone.utc) + dt.timedelta(days=i + 1)
            for i in range(count)]


def upload_all(story, teasers, record, cfg, disclosure, save):
    """Upload each teaser once as a scheduled Short. Progress lives in record["teasers"]; `save` persists history."""
    from . import upload
    done = {t["label"]: t for t in record.setdefault("teasers", [])}
    slots = publish_slots(len(teasers))
    for n, (teaser, when) in enumerate(zip(teasers, slots), 1):
        entry = done.get(teaser["label"])
        if entry and entry.get("id"):
            continue
        if entry and entry.get("pending"):
            log(f"Teaser {teaser['label']} upload state is uncertain; skipping (reconcile its ID in history)")
            continue
        entry = {"label": teaser["label"], "pending": True, "publish_at": when.strftime("%Y-%m-%dT%H:%M:%SZ")}
        record["teasers"].append(entry)
        save()
        meta = metadata(story, teaser, record["film_id"], n, disclosure)
        meta["publish_at"] = entry["publish_at"]
        entry["id"] = upload.upload_video(teaser["path"], meta, cfg)
        entry.pop("pending")
        save()
        log(f"Teaser scheduled for {entry['publish_at']}: https://youtu.be/{entry['id']}")
