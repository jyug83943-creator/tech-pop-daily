"""Render and inspect actual image transitions in isolation. Never publishes."""
import json
from pathlib import Path

import numpy as np
from imageio_ffmpeg import read_frames
from PIL import Image

from . import render
from .common import ROOT, run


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
    for style in ("slide-left", "slide-right", "dissolve"):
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
        else:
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


if __name__ == "__main__":
    print(json.dumps(check_transitions(), indent=2))
