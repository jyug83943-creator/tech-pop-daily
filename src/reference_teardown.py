"""Measure reference Shorts so a preset can be tuned to numbers, not guesses.

Offline: ffmpeg (via imageio-ffmpeg) + numpy + Pillow. Never uploads or downloads.
Measures pacing (cuts), activity, colour, where graphics sit on screen, loudness and
sound-hit density. It cannot read text, so caption size and font are not measured:
check those on the contact sheets.

    python -m src.reference_teardown                       # assets/references/*.mp4
    python -m src.reference_teardown a.mp4 b.mp4 --compare out/apollo-real-footage-edit.mp4
"""
import argparse
import json
import re
import subprocess
from pathlib import Path

import numpy as np
from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image

from .common import ROOT, run

REFERENCES = ROOT / "assets" / "references"
OUTPUT = ROOT / "data" / "reference"
SAMPLE_FPS, SW, SH = 15, 108, 192
AUDIO_RATE = 16000
BANDS = 8


def decode_frames(video, fps=SAMPLE_FPS):
    """Return (frames uint8 [n,SH,SW,3], duration seconds) sampled at `fps`."""
    cmd = [get_ffmpeg_exe(), "-v", "error", "-i", str(video), "-an", "-vf",
           f"fps={fps},scale={SW}:{SH}:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    raw = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True).stdout
    size = SW * SH * 3
    frames = np.frombuffer(raw[: len(raw) // size * size], dtype=np.uint8).reshape(-1, SH, SW, 3)
    return frames, len(frames) / fps


def detect_cuts(frames, fps=SAMPLE_FPS, floor=14.0, ratio=3.5):
    """Hard-cut times. A cut is a mean absolute luma jump well above the local activity."""
    if len(frames) < 3:
        return [], np.zeros(0)
    luma = frames.astype(np.float32) @ np.array([.299, .587, .114], dtype=np.float32)
    diff = np.abs(np.diff(luma, axis=0)).mean(axis=(1, 2))
    cuts = []
    for i, d in enumerate(diff):
        window = np.delete(diff[max(0, i - 6): i + 7], min(i, 6))
        local = float(np.median(window)) if len(window) else 0.0
        if d >= floor and d >= ratio * max(local, 1.0):
            if not cuts or (i + 1) / fps - cuts[-1] > 0.25:
                cuts.append(round((i + 1) / fps, 3))
    return cuts, diff


def band_profile(frames):
    """Share of horizontal-edge energy per vertical band: where text and graphics sit."""
    luma = frames.astype(np.float32) @ np.array([.299, .587, .114], dtype=np.float32)
    energy = np.abs(np.diff(luma, axis=2)).mean(axis=(0, 2))
    usable = len(energy) // BANDS * BANDS
    bands = energy[:usable].reshape(BANDS, -1).mean(axis=1)
    return [round(float(x), 3) for x in bands / max(bands.sum(), 1e-6)]


def colour_stats(frames):
    f = frames.astype(np.float32) / 255
    mx, mn = f.max(axis=3), f.min(axis=3)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
    luma = f @ np.array([.299, .587, .114], dtype=np.float32)
    return {"brightness": round(float(luma.mean()), 3), "contrast": round(float(luma.std()), 3),
            "saturation": round(float(sat.mean()), 3)}


def sound_hits(video):
    """Loudness, plus transient density (hits per 10 s) from a 20 ms RMS envelope."""
    out = {}
    probe = run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-map", "0:a:0",
                 "-af", "loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json", "-f", "null", "-"])
    match = re.search(r'\{\s*"input_i".*?\}', probe.stderr, re.S)
    if match:
        m = json.loads(match.group(0))
        out.update(lufs=round(float(m["input_i"]), 1), true_peak=round(float(m["input_tp"]), 1),
                   lra=round(float(m["input_lra"]), 1))
    cmd = [get_ffmpeg_exe(), "-v", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", str(AUDIO_RATE),
           "-f", "f32le", "-"]
    pcm = np.frombuffer(subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout, np.float32)
    hop = AUDIO_RATE // 50
    if len(pcm) < hop * 10:
        return out
    rms = np.sqrt((pcm[: len(pcm) // hop * hop].reshape(-1, hop) ** 2).mean(axis=1)) + 1e-9
    db = 20 * np.log10(rms)
    # A hit: >=9 dB rise within 40 ms, spaced at least 0.25 s apart.
    rise = db[2:] - db[:-2]
    hits, last = 0, -99
    for i in np.where((rise >= 9) & (db[2:] > db.max() - 30))[0]:
        if i - last >= 13:
            hits, last = hits + 1, i
    seconds = len(pcm) / AUDIO_RATE
    out["hits_per_10s"] = round(hits / max(seconds, 1e-6) * 10, 1)
    out["dynamic_range_db"] = round(float(np.percentile(db, 95) - np.percentile(db, 10)), 1)
    return out


def analyse(video, sheet_dir=None):
    video = Path(video)
    frames, duration = decode_frames(video)
    cuts, diff = detect_cuts(frames)
    edges = [0.0, *cuts, duration]
    shots = np.diff(edges)
    calm = diff[diff < 14] if len(diff) else diff
    report = {
        "file": video.name, "duration": round(duration, 2),
        "cuts": len(cuts), "cut_times": cuts,
        "avg_shot_s": round(float(shots.mean()), 2), "median_shot_s": round(float(np.median(shots)), 2),
        "shortest_shot_s": round(float(shots.min()), 2), "first_cut_s": cuts[0] if cuts else None,
        "cuts_per_10s": round(len(cuts) / max(duration, 1e-6) * 10, 1),
        "camera_activity": round(float(np.median(calm)), 2) if len(calm) else 0.0,
        "band_edge_share_top_to_bottom": band_profile(frames),
        **colour_stats(frames),
    }
    try:
        report["audio"] = sound_hits(video)
    except RuntimeError:
        report["audio"] = {}
    if sheet_dir:
        report["contact_sheet"] = str(contact_sheet(frames, cuts, sheet_dir / f"{video.stem}.contact.jpg"))
    return report


def contact_sheet(frames, cuts, target, columns=8):
    """First frame after each cut (hook first), 8 per row, for judging layout and type by eye."""
    picks = [0, *[min(int(c * SAMPLE_FPS) + 1, len(frames) - 1) for c in cuts]][: columns * 3]
    rows = (len(picks) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * SW, rows * SH))
    for n, index in enumerate(picks):
        sheet.paste(Image.fromarray(frames[index]), (n % columns * SW, n // columns * SH))
    target.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(target, quality=85)
    return target


def summarise(reports):
    keys = ["avg_shot_s", "median_shot_s", "first_cut_s", "cuts_per_10s", "camera_activity",
            "brightness", "contrast", "saturation"]
    rows = {k: [r[k] for r in reports if r.get(k) is not None] for k in keys}
    audio = {k: [r["audio"][k] for r in reports if k in r.get("audio", {})]
             for k in ("lufs", "true_peak", "hits_per_10s", "dynamic_range_db")}
    return {k: round(float(np.median(v)), 2) for k, v in {**rows, **audio}.items() if v}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("videos", nargs="*", help="reference MP4s (default: assets/references/*.mp4)")
    parser.add_argument("--compare", help="our own render to compare against the reference median")
    args = parser.parse_args(argv)
    videos = [Path(v) for v in args.videos] or sorted(REFERENCES.glob("*.mp4"))
    if not videos:
        raise SystemExit(f"No reference MP4s. Put 2-5 Shorts into {REFERENCES}")
    reports = [analyse(v, OUTPUT) for v in videos]
    result = {"references": reports, "median": summarise(reports)}
    if args.compare:
        ours = analyse(args.compare, OUTPUT)
        result["ours"] = ours
        median = result["median"]
        result["gap"] = {k: round(ours[k] - median[k], 2)
                         for k in ("avg_shot_s", "cuts_per_10s", "camera_activity", "brightness",
                                   "contrast", "saturation") if ours.get(k) is not None and k in median}
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "teardown.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "references"}, indent=2))
    for r in reports:
        print(f"{r['file']}: {r['duration']}s, {r['cuts']} cuts, avg shot {r['avg_shot_s']}s, "
              f"first cut {r['first_cut_s']}s, hits/10s {r['audio'].get('hits_per_10s')}, "
              f"LUFS {r['audio'].get('lufs')}")
    print(f"Saved {OUTPUT / 'teardown.json'}")


if __name__ == "__main__":
    main()
