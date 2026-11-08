"""Render and inspect actual image transitions in isolation. Never publishes."""
import json
from pathlib import Path

import numpy as np
from imageio_ffmpeg import read_frames
from PIL import Image

from . import render
from .creative import XFADE_TRANSITIONS
from .common import ROOT, run


def check_looks(destination=None):
    """Compile every rotating grade/frame with FFmpeg before it reaches a daily render."""
    from .creative import FRAMES, GRADES, look_filter
    root = Path(destination) if destination else ROOT / ".runtime/editing-check"
    root.mkdir(parents=True, exist_ok=True)
    result = {}
    for grade in GRADES:
        for frame in FRAMES:
            recipe = {"grade": grade, "frame": frame, "palette": 0}
            output = root / f"look-{grade}-{frame}.jpg"
            run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i",
                 "testsrc2=size=1080x1920:rate=30", "-vf",
                 look_filter({"creative": {"recipe": recipe}}) + ",scale=270:480",
                 "-frames:v", "1", str(output)])
            with Image.open(output) as image:
                if image.size != (270, 480) or image.getbbox() is None:
                    raise RuntimeError(f"Missing graded picture: {grade}/{frame}")
            result[f"{grade}/{frame}"] = "PASS"
    return result


def check_transitions(destination=None):
    root = Path(destination) if destination else ROOT / ".runtime/editing-check"
    root.mkdir(parents=True, exist_ok=True)
    colors = [(210, 40, 35), (25, 55, 205)]
    parts = []
    for i, color in enumerate(colors):
        source = root / f"color-{i}.png"
        Image.new("RGB", (1080, 1920), color).save(source)
        parts.append(render.render_scene({"kind": "image", "path": source, "motion": "hold",
                                          "effect": "none", "transition": "cut"}, .6, i, root))
    result = {}
    for style in ("slide-left", "slide-right", "dissolve", *XFADE_TRANSITIONS):
        work = root / style
        work.mkdir(exist_ok=True)
        joined = render.transition_parts(parts, [{"transition": "cut"},
                          {"transition": style, "transition_seconds": .18}], [.6, .6], work)
        reader = read_frames(str(joined[-1]), pix_fmt="rgb24")
        meta = next(reader)
        frames = [np.frombuffer(frame, dtype=np.uint8).reshape(1920, 1080, 3) for frame in reader]
        if meta["size"] != (1080, 1920) or len(frames) != 18:
            raise RuntimeError(f"Transition changed the picture timeline: {style}")
        start, end = frames[0].mean(axis=(0, 1)), frames[-1].mean(axis=(0, 1))
        if not (start[0] > start[2] + 100 and end[2] > end[0] + 100):
            raise RuntimeError(f"Transition does not reveal the next picture: {style}")
        middle = frames[2]
        if style.startswith("slide"):
            left, right = middle[:, :100].mean(axis=(0, 1)), middle[:, -100:].mean(axis=(0, 1))
            incoming_left = left[2] > left[0]
            incoming_right = right[2] > right[0]
            expected = (False, True) if style == "slide-left" else (True, False)
            if (incoming_left, incoming_right) != expected:
                raise RuntimeError(f"Slide direction is wrong: {style}")
        elif style == "dissolve":
            average = middle.mean(axis=(0, 1))
            if not (average[0] > 40 and average[2] > 40):
                raise RuntimeError("Dissolve did not blend the pictures")

        run(["ffmpeg", "-v", "error", "-i", str(joined[-1]), "-f", "null", "-"])
        sheet = Image.new("RGB", (648, 384))
        for index, frame in enumerate((frames[0], middle, frames[-1])):
            sheet.paste(Image.fromarray(frame).resize((216, 384)), (index * 216, 0))
        sheet.save(work / "transition-check.jpg")
        result[style] = {"status": "PASS", "frames": len(frames), "duration": .6}
    (root / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def check_master_timeline(destination=None):
    """Exercise mixed still/video inputs through the actual final compositor."""
    import soundfile as sf
    from . import captions
    root = Path(destination) if destination else ROOT / ".runtime/editing-check"
    root.mkdir(parents=True, exist_ok=True)
    for i, color in enumerate(((210, 40, 35), (25, 55, 205))):
        Image.new("RGB", (1080, 1920), color).save(root / f"color-{i}.png")
    clip = render.render_scene({"kind": "image", "path": root / "color-1.png", "motion": "hold",
                                "transition": "cut", "effect": "none"}, .6, 9, root)
    total = 1.8
    time = np.arange(round(total * 48000)) / 48000
    signal = (.15 * np.sin(2 * np.pi * 220 * time)).astype(np.float32)
    sf.write(root / "check-voice.wav", signal, 48000)
    sf.write(root / "check-music.wav", signal * .1, 48000)
    voice = {"wav": root / "check-voice.wav", "words": [],
             "sentences": [{"start": 0}, {"start": .6}, {"start": 1.2}]}
    scenes = [{"kind": "image", "path": root / "color-0.png"}, {"kind": "video", "path": clip},
              {"kind": "image", "path": root / "color-0.png"}]
    ass = captions.build_ass([], "TIMELINE CHECK", "", total, root / "captions.ass")
    cfg = {"music": {"volume": .1}, "cartoon": {"enabled": False},
           "visuals": {"fullscreen": True, "documentary_layout": True}}
    target = root / "master-check.mp4"
    render.render_video(scenes, [.6] * 3, voice, {"path": root / "check-music.wav", "generated": True},
                        ass, total, cfg, root, target, show_end_logo=False)
    reader = read_frames(str(target), pix_fmt="rgb24")
    meta = next(reader)
    frames = sum(1 for _ in reader)
    # Output/mux boundaries can differ by one frame; whole missing shots cannot.
    if abs(frames - 54) > 1 or abs(meta["duration"] - total) > .1 or not meta.get("audio_codec"):
        raise RuntimeError(f"Final compositor lost picture frames or audio: {frames} frames")
    return {"status": "PASS", "frames": frames, "duration": meta["duration"], "audio": True}


if __name__ == "__main__":
    print(json.dumps({"transitions": check_transitions(), "master": check_master_timeline()}, indent=2))
