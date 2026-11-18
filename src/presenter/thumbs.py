"""Thumbnails from the presenter photo (assets/presenter/me_cutout.png) over the video's set."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from src.presenter import overlay
from src.presenter.avatar import PRESENTER
from src.presenter.sets import STYLES, Set


def _person(height: int) -> Image.Image:
    im = Image.open(PRESENTER / "me_cutout.png").convert("RGBA")
    x0, y0, x1, y1 = im.getbbox()
    bh = y1 - y0
    upper = im.crop((x0, max(0, y0 - 20), x1, y0 + int(bh * 0.58)))      # head to waist
    s = height / upper.height
    return upper.resize((int(upper.width * s), height), Image.LANCZOS)


def thumbnail(script: dict, out: Path, size=(1280, 720)) -> Path:
    W, H = size
    style = script.get("bg", "studio")
    accent, ink, _ = STYLES.get(style, STYLES["studio"])
    bg = Set(style, W, H, seed=11, defocus=3.0).frame(2.0)
    bg = cv2.convertScaleAbs(bg, alpha=0.8, beta=0)
    canvas = Image.fromarray(cv2.cvtColor(bg, cv2.COLOR_BGR2RGB)).convert("RGBA")

    person = _person(int(H * 1.05))
    a = person.split()[3]
    glow = Image.new("RGBA", person.size, overlay._rgb(accent) + (0,))
    glow.putalpha(a.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(14)))
    px = W - person.width + int(person.width * 0.08)
    py = H - person.height + int(H * 0.05)
    canvas.alpha_composite(glow, (px, py))
    canvas.alpha_composite(person, (px, py))

    text = (script.get("thumb_text") or script["title"]).upper()
    d = ImageDraw.Draw(canvas)
    max_w = int(W * 0.56)
    f = overlay.fit(text, overlay.ANTON, 150, max_w * 2, 60)
    lines = overlay.wrap(text, f, max_w)
    while len(lines) > 3 and f.size > 60:
        f = overlay.font(overlay.ANTON, f.size - 8)
        lines = overlay.wrap(text, f, max_w)
    y = (H - len(lines) * f.size * 1.05) / 2
    for i, ln in enumerate(lines):
        col = overlay._rgb(accent) if i == len(lines) - 1 else (255, 255, 255)
        d.text((int(W * 0.045), int(y)), ln, font=f, fill=col, stroke_width=max(4, f.size // 14), stroke_fill=(0, 0, 0))
        y += f.size * 1.05
    if script.get("chip"):
        chip = overlay.chip(script["chip"], accent, ink, 0.8).rgba_image()
        canvas.alpha_composite(chip, (int(W * 0.045), int(H * 0.06)))
    canvas.convert("RGB").save(out, quality=93)
    return out
