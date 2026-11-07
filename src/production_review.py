"""Local master checks, contact sheets and edit notes. Never publishes.

python -m src.production_review out/my-video.json
"""
import argparse
import json
import math
import re
import tempfile
from pathlib import Path

from imageio_ffmpeg import read_frames
from PIL import Image, ImageDraw, ImageFont

from .common import FONTS, load_config, log, run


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
        spec = cfg.get("video", {})
        if meta["size"] != (spec.get("width", 1080), spec.get("height", 1920)):
            risks.append("export dimensions do not match the video specification")
        if abs(meta["fps"] - spec.get("fps", 30)) > 0.01:
            risks.append("export frame rate does not match the video specification")
        if not meta.get("audio_codec"):
            risks.append("export has no audio track")
        if expected_duration is not None and abs(meta["duration"] - expected_duration) > 0.15:
            risks.append("export duration differs from the planned narration")
        result = run(["ffmpeg", "-hide_banner", "-nostats", "-v", "info", "-xerror",
                      "-i", str(video), "-map", "0:v:0", "-map", "0:a:0",
                      "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"])
        report["full_decode"] = "PASS"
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
                 "-frames:v", "1", "-vf", "scale=270:480:force_original_aspect_ratio=decrease,"
                 "pad=270:480:(ow-iw)/2:(oh-ih)/2", str(frame)])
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
    target = video.with_suffix(".review.md")
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target


def build_review(video, info, cfg):
    video = Path(video).resolve()
    expected = info.get("seconds")
    if expected is None and info.get("shots"):
        expected = sum(s["seconds"] for s in info["shots"])
    report = validate_master(video, cfg, expected)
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
    if report["status"] != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
