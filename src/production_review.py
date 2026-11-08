"""Local master checks, contact sheets and edit notes. Never publishes.

python -m src.production_review out/my-video.json
"""
import argparse
import hashlib
import json
import math
import re
import tempfile
from pathlib import Path

from imageio_ffmpeg import read_frames
from PIL import Image, ImageDraw, ImageFont

from .common import FONTS, ffprobe_duration, load_config, log, run


def master_fingerprint(video):
    digest = hashlib.sha256()
    with Path(video).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def review_current_master(video, info):
    saved = info.get("quality_checks", {}).get("master", {})
    if saved.get("status") != "PASS" or not saved.get("sha256"):
        return ["master needs a completed review with a file fingerprint"]
    try:
        actual = master_fingerprint(video)
    except OSError:
        return ["reviewed master file is missing or unreadable"]
    if saved["sha256"] != actual:
        return ["master changed after review; run src.production_review again"]
    return []


def review_production(info, cfg, work=None):
    """Check rendered evidence and the source/shot plan, never claim to judge taste."""
    from . import shorts_playbook, visuals, creative
    features = info.get("production", {})
    evidence = dict(info.get("production_evidence", {}))
    if work is not None:
        work = Path(work)
        ass = work / "captions.ass"
        text = ass.read_text(encoding="utf-8") if ass.exists() else ""
        evidence["caption_events"] = len(re.findall(r"^Dialogue:.*?,Cap,", text, re.M))
        evidence["cartoon_seconds"] = ffprobe_duration(work / "cartoon-overlay.mov")
        levels = work / "cartoon-mix.levels.json"
        evidence["sound_levels"] = json.loads(levels.read_text(encoding="utf-8")) if levels.exists() else {}
        info["production_evidence"] = evidence
    media = info.get("media", [])
    real = [m for m in media if m.get("kind") in ("image", "video")]
    levels = evidence.get("sound_levels", {})
    checks = {
        "fullscreen_visuals": bool(real) and features.get("fullscreen") is True and all(m.get("fullscreen") for m in real),
        "animated_edit": features.get("animated_edit") is True,
        "cartoon_animation": (features.get("cartoon") is True and info.get("seconds", 0) > 0
                              and evidence.get("cartoon_seconds", 0) > 0
                              and evidence.get("cartoon_seconds", 0) >= info.get("seconds", 0) - .1),
        "animated_captions": evidence.get("caption_events", 0) > 0,
        "transition_plan": bool(real) and all(m.get("transition") in creative.TRANSITIONS for m in real),
        "visual_effects": any(m.get("effect") in ("focus", "impact") for m in real),
        "sound_effects": features.get("sound_effects") is True and -100 < levels.get("sfx_to_voice_db", -200) <= -6,
        "voice_preserved": levels.get("voice_retimed") is False and levels.get("ducking") is False,
    }
    source_review = visuals.assess_visuals(media, cfg)
    script_review = shorts_playbook.predict(info.get("script", {}), info.get("scene_durations", []), info.get("seconds", 0))
    risks = list(source_review["risks"]) + list(script_review["risks"])
    if cfg.get("review", {}).get("enforce_creative_package"):
        risks += [f"required production feature missing: {name}" for name, passed in checks.items() if not passed]
    return {"status": "WARN" if risks else "PASS", "risks": risks, "checks": checks,
            "sources": source_review, "script": script_review,
            "manual_review": ["factual accuracy", "crop/framing", "caption sync/readability", "creative quality"]}


def validate_master(video, cfg, expected_duration=None):
    """Decode both streams, and measure the exported audio rather than its inputs."""
    video = Path(video).resolve()
    report = {"status": "WARN", "risks": [], "file": str(video), "full_decode": "FAIL"}
    risks = report["risks"]
    try:
        frames = read_frames(str(video))
        try:
            meta = next(frames)
        finally:
            frames.close()
        report.update(width=meta["size"][0], height=meta["size"][1], fps=meta["fps"],
                      duration=meta["duration"], size_mb=round(video.stat().st_size / 1e6, 2))
        report["sha256"] = master_fingerprint(video)
        spec = cfg.get("video", {})
        if meta["size"] != (spec.get("width", 1080), spec.get("height", 1920)):
            risks.append("export dimensions do not match the video specification")
        if abs(meta["fps"] - spec.get("fps", 30)) > 0.01:
            risks.append("export frame rate does not match the video specification")
        if not meta.get("audio_codec"):
            risks.append("export has no audio track")
        if expected_duration is not None and abs(meta["duration"] - expected_duration) > 0.15:
            risks.append("export duration differs from the planned narration")
        result = run(["ffmpeg", "-hide_banner", "-nostats", "-v", "info", "-xerror", "-progress", "pipe:1",
                      "-i", str(video), "-map", "0:v:0", "-map", "0:a:0",
                      "-vf", "freezedetect=n=0.0001:d=0.4,blackdetect=d=0.3:pix_th=0.05",
                      "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"])
        report["full_decode"] = "PASS"
        counts = re.findall(r"^frame=(\d+)\s*$", getattr(result, "stdout", ""), re.M)
        if counts:
            report["decoded_video_frames"] = int(counts[-1])
            picture_seconds = report["decoded_video_frames"] / meta["fps"]
            report["decoded_video_seconds"] = round(picture_seconds, 3)
            if expected_duration is not None and abs(picture_seconds - expected_duration) > .15:
                risks.append("decoded picture duration differs from narration; audio/container duration can hide missing frames")
        freezes = [float(x) for x in re.findall(r"freeze_start:\s*([\d.]+)", result.stderr)]
        black = [float(x) for x in re.findall(r"black_start:\s*([\d.]+)", result.stderr)]
        report["visual_continuity"] = {"freeze_start_seconds": freezes, "black_gap_start_seconds": black}
        if freezes:
            risks.append("export contains a frozen span of at least 0.4 seconds")
        if black:
            risks.append("export contains a black gap of at least 0.3 seconds")
        match = re.search(r'\{\s*"input_i".*?\}', result.stderr, re.S)
        if not match:
            risks.append("export audio loudness could not be measured")
        else:
            measured = json.loads(match.group(0))
            loudness, peak = float(measured["input_i"]), float(measured["input_tp"])
            report["audio"] = {"integrated_lufs": loudness if math.isfinite(loudness) else None,
                               "true_peak_dbtp": peak if math.isfinite(peak) else None}
            if not math.isfinite(loudness) or not -18 <= loudness <= -11:
                risks.append("export audio is silent or outside the -18 to -11 LUFS review range")
            if not math.isfinite(peak) or peak > -1.0:
                risks.append("export audio true peak exceeds -1 dBTP or could not be measured")
    except (OSError, RuntimeError, ValueError, KeyError, StopIteration) as exc:
        risks.append(f"master inspection failed ({type(exc).__name__})")
    report["status"] = "WARN" if risks else "PASS"
    return report


def shots_from_artifact(info):
    """Accept regular pipeline artifacts and explicit archival storyboards."""
    script = info.get("script", {})
    media = info.get("media", [])
    durations = info.get("scene_durations", [])
    if not media and info.get("sources") and info.get("shots"):
        media = [info["sources"][s["asset"]] for s in info["shots"]]
        durations = [s["seconds"] for s in info["shots"]]
    shots, position = [], 0.0
    for index, sentence in enumerate(script.get("sentences", [])):
        dur = float(durations[index]) if index < len(durations) else 0.0
        asset = media[index] if index < len(media) else {}
        shots.append({"shot": index + 1, "start": position, "end": position + dur,
                      "text": sentence.get("text", ""), "onscreen": sentence.get("onscreen", ""),
                      "kind": asset.get("kind", "unknown"), "motion": asset.get("motion", "source motion"),
                      "transition": asset.get("transition", "cut"),
                      "effect": asset.get("effect", "none"),
                      "source_url": asset.get("source_url", ""), "credit": asset.get("credit", "")})
        position += dur
    return shots


def sample_times(shots, duration):
    """Include the opening, shot middles and ending; bound sheet size for long edits."""
    times = [min(0.1, duration / 2)]
    times += [(s["start"] + s["end"]) / 2 for s in shots if s["end"] > s["start"]]
    times += [max(0, duration - 0.12)]
    times = sorted({round(min(max(0, t), max(0, duration - 0.04)), 3) for t in times})
    if len(times) > 15:
        times = [times[round(i * (len(times) - 1) / 14)] for i in range(15)]
    return times


def contact_sheet(video, shots, duration):
    times = sample_times(shots, duration)
    font = ImageFont.truetype(str(FONTS / "Poppins-SemiBold.ttf"), 15)
    sheet = Image.new("RGB", (3 * 270, math.ceil(len(times) / 3) * 516), (10, 17, 28))
    draw = ImageDraw.Draw(sheet)
    with tempfile.TemporaryDirectory(prefix="review_", dir=video.parent) as folder:
        for i, at in enumerate(times):
            frame = Path(folder) / f"{i}.jpg"
            run(["ffmpeg", "-y", "-v", "error", "-ss", str(at), "-i", str(video),
                 "-frames:v", "1", "-vf", "scale=270:480:force_original_aspect_ratio=decrease:out_range=pc,"
                 "pad=270:480:(ow-iw)/2:(oh-ih)/2,format=yuvj420p", "-color_range", "pc", str(frame)])
            x, y = (i % 3) * 270, (i // 3) * 516
            with Image.open(frame) as image:
                sheet.paste(image, (x, y))
            shot = next((s["shot"] for s in shots if s["start"] <= at < s["end"]), "-")
            draw.text((x + 10, y + 486), f"{at:.2f}s  /  SHOT {shot}", fill="white", font=font)
    target = video.with_suffix(".contact.jpg")
    sheet.save(target, quality=92)
    return target


def write_beat_sheet(video, info, shots, report):
    def cell(value):
        return str(value).replace("|", "/").replace("\n", " ")
    lines = [f"# {info.get('meta', {}).get('title', video.stem)}", "",
             f"Master inspection: **{report['status']}**. Full decode: {report['full_decode']}.", "",
             "These checks measure the file. Review the sampled frames and watch the complete video for factual accuracy,",
             "caption timing, text clipping, visual relevance and editorial quality.", "",
             "| Shot | Time | Narration | On-screen card | Motion / transition / effect | Source |",
             "|---|---|---|---|---|---|"]
    for s in shots:
        lines.append(f"| {s['shot']} | {s['start']:.2f}–{s['end']:.2f}s | {cell(s['text'])} | "
                     f"{cell(s['onscreen'])} | {cell(s['motion'])} / {cell(s['transition'])} / {cell(s['effect'])} | {cell(s['source_url'])} |")
    if report["risks"]:
        lines += ["", "Needs review:", "", *[f"- {r}" for r in report["risks"]]]
    lines += ["", "## Editorial and publishing review", "",
              "- Watch the first three seconds: show the actual subject immediately and make a specific promise.",
              "- Check captions and source objects at phone size; watch every transition and reaction cue.",
              "- Watch twice in a row: the payoff should resolve the hook and the restart should feel natural.",
              "- Check title/description against the actual story; keep hashtags specific and focused.",
              "- Use the source/credit record for imagery and the supplied or synthesized soundtrack.",
              "- If using platform trending audio, select it in that platform's editor before posting.",
              "- Select a relevant Related Video and themed playlist in Studio when appropriate.",
              "- Review actual comments and 48-hour/7-day measurements; record one variable per variant.",
              "- Keep experimental variants as drafts until deliberately selected for posting.", ""]
    target = video.with_suffix(".review.md")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def build_review(video, info, cfg, work=None):
    video = Path(video).resolve()
    expected = info.get("seconds")
    if expected is None and info.get("shots"):
        expected = sum(s["seconds"] for s in info["shots"])
    report = validate_master(video, cfg, expected)
    production = review_production(info, cfg, work)
    report["production"] = production
    report["risks"].extend(production["risks"])
    report["status"] = "WARN" if report["risks"] else "PASS"
    shots = shots_from_artifact(info)
    if report.get("duration", 0) > 0 and report["full_decode"] == "PASS":
        try:
            report["contact_sheet"] = str(contact_sheet(video, shots, report["duration"]))
        except (OSError, RuntimeError, ValueError) as exc:
            report["risks"].append(f"contact sheet failed ({type(exc).__name__})")
            report["status"] = "WARN"
    report["beat_sheet"] = str(write_beat_sheet(video, info, shots, report))
    video.with_suffix(".validation.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    log(f"Master inspection: {report['status']}" + (": " + "; ".join(report["risks"]) if report["risks"] else ""))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("metadata", type=Path)
    args = parser.parse_args()
    info = json.loads(args.metadata.read_text(encoding="utf-8"))
    report = build_review(args.metadata.with_suffix(".mp4"), info, load_config())
    info.setdefault("quality_checks", {})["master"] = report
    pending = args.metadata.with_suffix(".tmp")
    pending.write_text(json.dumps(info, indent=2, ensure_ascii=False), encoding="utf-8")
    pending.replace(args.metadata)
    if report["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
