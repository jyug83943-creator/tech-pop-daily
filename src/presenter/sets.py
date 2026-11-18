"""Animated sets drawn in code, one per mood. No stock footage, no copyrighted art.

Each set is a painted plate (built once, a little larger than the frame and softly
defocused like a portrait lens) plus cheap per-frame life: slow camera drift and
particles. `Set.frame(t)` returns a BGR frame.
"""
from __future__ import annotations

import math
import random

import cv2
import numpy as np

STYLES = {
    # name: (accent BGR, text-on-accent BGR, label)
    "conspiracy": ((48, 48, 230), (255, 255, 255), "evidence board"),
    "banned":     ((40, 200, 255), (10, 10, 10), "banned vault"),
    "anime":      ((180, 120, 255), (255, 255, 255), "anime twilight"),
    "grandline":  ((60, 190, 255), (10, 10, 10), "grand line sunset"),
    "cinema":     ((80, 200, 240), (10, 10, 10), "movie theatre"),
    "neon":       ((240, 230, 40), (10, 10, 10), "neon grid"),
    "mystery":    ((200, 210, 90), (10, 10, 10), "foggy forest"),
    "studio":     ((255, 120, 170), (255, 255, 255), "creator studio"),
}
MARGIN = 0.10


def _grad(h, w, stops):
    """Vertical gradient. stops: [(pos 0..1, (b,g,r)), ...]"""
    ys = np.linspace(0, 1, h)[:, None]
    out = np.zeros((h, 3), np.float32)
    pos = [p for p, _ in stops]
    for c in range(3):
        out[:, c] = np.interp(ys[:, 0], pos, [col[c] for _, col in stops])
    return np.repeat(out[:, None, :], w, axis=1)


def _glow(img, center, radius, color, strength=1.0):
    h, w = img.shape[:2]
    yy, xx = np.ogrid[:h, :w]
    d = np.sqrt((xx - center[0]) ** 2 + (yy - center[1]) ** 2) / radius
    g = np.exp(-d ** 2) * strength
    img += g[..., None] * np.array(color, np.float32)[None, None, :]


def _vignette(img, amount=0.55):
    h, w = img.shape[:2]
    yy, xx = np.ogrid[:h, :w]
    d = np.sqrt(((xx - w / 2) / (w / 2)) ** 2 + ((yy - h / 2) / (h / 2)) ** 2)
    img *= (1 - amount * np.clip(d - 0.35, 0, 1) ** 1.6)[..., None]


# ───────────────────────────── plates ─────────────────────────────

def _conspiracy(h, w, rng):
    img = _grad(h, w, [(0, (28, 44, 52)), (1, (18, 28, 34))])
    noise = rng.normal(0, 9, (h // 4, w // 4)).astype(np.float32)
    img += cv2.resize(noise, (w, h))[..., None]
    pins = []
    for _ in range(9):                                     # same count at any resolution
        cx, cy = rng.uniform(0.05, 0.95) * w, rng.uniform(0.04, 0.80) * h
        pw, ph = rng.uniform(0.13, 0.24) * w, rng.uniform(0.08, 0.15) * h
        ang = rng.uniform(-9, 9)
        photo = rng.random() < 0.4
        col = (58, 60, 66) if photo else (150, 168, 180)
        box = cv2.boxPoints(((cx, cy), (pw, ph), ang)).astype(np.int32)
        cv2.fillConvexPoly(img, box + 6, (8, 12, 14))
        cv2.fillConvexPoly(img, box, col)
        if photo:
            inner = cv2.boxPoints(((cx, cy), (pw * 0.86, ph * 0.80), ang)).astype(np.int32)
            cv2.fillConvexPoly(img, inner, (40, 44, 50))
            cv2.circle(img, (int(cx), int(cy - ph * 0.08)), int(ph * 0.18), (90, 92, 98), -1)
        else:
            for k in range(4):
                y = cy - ph * 0.28 + k * ph * 0.17
                cv2.line(img, (int(cx - pw * 0.38), int(y)), (int(cx + pw * rng.uniform(0, 0.38)), int(y)),
                         (120, 120, 130), max(2, w // 500))
        pins.append((int(cx), int(cy - ph * 0.42)))
    for i in range(0, len(pins), 2):                 # a few strings, not a web
        j = rng.integers(0, len(pins))
        if j != i:
            cv2.line(img, pins[i], pins[j], (30, 30, 200), max(2, w // 400), cv2.LINE_AA)
    for p in pins:
        cv2.circle(img, p, max(6, w // 110), (40, 40, 220), -1, cv2.LINE_AA)
        cv2.circle(img, (p[0] - 3, p[1] - 3), max(2, w // 400), (180, 180, 255), -1, cv2.LINE_AA)
    _glow(img, (w * 0.5, h * 0.18), w * 0.7, (40, 90, 140), 0.35)   # desk lamp warmth
    _vignette(img, 0.75)
    return img


def _banned(h, w, rng):
    img = _grad(h, w, [(0, (14, 12, 22)), (0.6, (10, 8, 28)), (1, (6, 6, 12))])
    _glow(img, (w * 0.5, h * 0.42), w * 0.65, (20, 20, 150), 0.9)
    # old CRT TVs stacked in the dark
    for _ in range(9):
        tw = rng.uniform(0.22, 0.36) * w
        th = tw * 0.78
        x, y = rng.uniform(-0.05, 0.85) * w, rng.uniform(0.02, 0.62) * h
        cv2.rectangle(img, (int(x), int(y)), (int(x + tw), int(y + th)), (26, 26, 30), -1)
        sx0, sy0 = max(0, int(x + tw * 0.08)), max(0, int(y + th * 0.10))
        sx1, sy1 = min(w, int(x + tw * 0.78)), min(h, int(y + th * 0.86))
        if sx1 - sx0 < 4 or sy1 - sy0 < 4:
            continue
        static = rng.integers(40, 150, ((sy1 - sy0) // 3 + 1, (sx1 - sx0) // 3 + 1, 1)).astype(np.float32)
        static = cv2.resize(static, (sx1 - sx0, sy1 - sy0), interpolation=cv2.INTER_NEAREST)
        img[sy0:sy1, sx0:sx1] = static[..., None] * np.array([0.8, 0.85, 1.0], np.float32) * 0.7
    # hazard tape
    for yc, ang in ((0.13, -8), (0.70, 6)):
        tape = np.zeros((h, w, 3), np.float32)
        mask = np.zeros((h, w), np.uint8)
        th = int(h * 0.055)
        cv2.rectangle(mask, (-w, int(h * yc)), (2 * w, int(h * yc) + th), 255, -1)
        stripe = ((np.arange(w)[None, :] + np.arange(h)[:, None]) // max(20, w // 18)) % 2
        tape[stripe == 0] = (20, 200, 250)
        tape[stripe == 1] = (15, 15, 15)
        M = cv2.getRotationMatrix2D((w / 2, h * yc), ang, 1.0)
        mask = cv2.warpAffine(mask, M, (w, h))
        a = (mask / 255.0)[..., None]
        img = img * (1 - a) + tape * a
    lines = np.ones((h, 1, 1), np.float32)
    lines[::4] = 0.78
    img *= lines
    _vignette(img, 0.7)
    return img


def _anime(h, w, rng):
    img = _grad(h, w, [(0, (60, 18, 30)), (0.35, (120, 40, 110)), (0.62, (110, 90, 240)), (0.8, (90, 150, 255)), (1, (40, 40, 80))])
    for _ in range(int(w * h / 2500)):
        x, y = int(rng.uniform(0, w)), int(rng.uniform(0, h * 0.45))
        b = rng.uniform(120, 255)
        img[y, x] = (b, b, b)
    _glow(img, (w * 0.72, h * 0.20), w * 0.14, (200, 230, 255), 1.0)
    cv2.circle(img, (int(w * 0.72), int(h * 0.20)), int(w * 0.075), (225, 240, 255), -1, cv2.LINE_AA)
    # skyline
    x = 0
    base = h * 0.80
    while x < w:
        bw = rng.uniform(0.05, 0.12) * w
        bh = rng.uniform(0.08, 0.30) * h
        cv2.rectangle(img, (int(x), int(base - bh)), (int(x + bw), h), (40, 18, 30), -1)
        for wy in np.arange(base - bh + 12, base, 22):
            for wx in np.arange(x + 8, x + bw - 8, 18):
                if rng.random() < 0.3:
                    cv2.rectangle(img, (int(wx), int(wy)), (int(wx + 7), int(wy + 9)), (120, 210, 255), -1)
        x += bw + rng.uniform(0, 0.02) * w
    _vignette(img, 0.45)
    return img


def _grandline(h, w, rng):
    img = _grad(h, w, [(0, (90, 40, 30)), (0.3, (90, 70, 200)), (0.52, (80, 160, 255)), (0.56, (90, 110, 160)), (1, (60, 30, 15))])
    sun = (w * 0.5, h * 0.50)
    _glow(img, sun, w * 0.45, (60, 140, 255), 0.9)
    cv2.circle(img, (int(sun[0]), int(sun[1])), int(w * 0.11), (150, 225, 255), -1, cv2.LINE_AA)
    hz = int(h * 0.545)
    img[hz:] = _grad(h - hz, w, [(0, (120, 110, 150)), (0.2, (110, 70, 40)), (1, (50, 25, 10))])
    for k in range(60):                      # sun path on water
        y = hz + int((k / 60) ** 1.6 * (h - hz))
        half = int(w * (0.02 + 0.18 * k / 60) * rng.uniform(0.5, 1.2))
        cv2.line(img, (int(sun[0] - half), y), (int(sun[0] + half), y), (120, 200, 255), max(1, h // 700), cv2.LINE_AA)
    # distant ship
    sx, sy = int(w * 0.20), hz
    hull = np.array([[sx - 60, sy - 18], [sx + 70, sy - 18], [sx + 50, sy], [sx - 45, sy]], np.int32)
    cv2.fillPoly(img, [hull * 1], (30, 20, 25))
    cv2.line(img, (sx, sy - 18), (sx, sy - 120), (30, 20, 25), 4)
    cv2.fillPoly(img, [np.array([[sx + 4, sy - 115], [sx + 55, sy - 70], [sx + 4, sy - 32]], np.int32)], (60, 80, 110))
    for _ in range(5):                       # gulls
        gx, gy = rng.uniform(0.1, 0.9) * w, rng.uniform(0.15, 0.4) * h
        s = rng.uniform(8, 16)
        cv2.ellipse(img, (int(gx - s), int(gy)), (int(s), int(s * 0.5)), 0, 200, 340, (40, 30, 40), 2, cv2.LINE_AA)
        cv2.ellipse(img, (int(gx + s), int(gy)), (int(s), int(s * 0.5)), 0, 200, 340, (40, 30, 40), 2, cv2.LINE_AA)
    _vignette(img, 0.5)
    return img


def _cinema(h, w, rng):
    img = _grad(h, w, [(0, (10, 8, 14)), (1, (6, 6, 8))])
    screen = (int(w * 0.18), int(h * 0.12), int(w * 0.82), int(h * 0.42))
    _glow(img, ((screen[0] + screen[2]) / 2, (screen[1] + screen[3]) / 2), w * 0.55, (140, 170, 200), 0.55)
    cv2.rectangle(img, screen[:2], screen[2:], (105, 120, 135), -1)
    for side in (0, 1):                       # velvet curtains
        cw = int(w * 0.24)
        xs = np.arange(cw)
        fold = 0.55 + 0.45 * np.cos(xs / cw * math.pi * 7) ** 2
        cur = np.zeros((h, cw, 3), np.float32)
        cur[:] = (np.array([20, 20, 120], np.float32)[None, :] * fold[:, None])[None, :, :]
        cur *= np.linspace(1.0, 0.6, h)[:, None, None]
        if side:
            img[:, w - cw:] = cur[:, ::-1]
        else:
            img[:, :cw] = cur
    for row in range(4):                      # seat rows
        y = int(h * (0.70 + row * 0.08))
        for x in range(-40, w + 40, int(w * 0.09)):
            cv2.ellipse(img, (x + (row % 2) * int(w * 0.045), y), (int(w * 0.04), int(h * 0.035)), 0, 180, 360, (16, 14, 22), -1)
    _vignette(img, 0.6)
    return img


def _neon(h, w, rng):
    img = _grad(h, w, [(0, (40, 8, 20)), (0.45, (110, 20, 90)), (0.55, (60, 10, 40)), (1, (25, 5, 15))])
    sun = (int(w * 0.5), int(h * 0.40))
    r = int(w * 0.26)
    disc = np.zeros((h, w), np.uint8)
    cv2.circle(disc, sun, r, 255, -1, cv2.LINE_AA)
    sg = _grad(h, w, [(0, (80, 220, 255)), (0.35, (80, 220, 255)), (0.48, (170, 60, 255)), (1, (170, 60, 255))])
    for k in range(7):
        y = int(sun[1] + r * (0.05 + k * 0.14))
        cv2.rectangle(disc, (0, y), (w, y + 4 + k * 3), 0, -1)
    a = (disc / 255.0)[..., None]
    _glow(img, sun, r * 1.6, (120, 40, 200), 0.6)
    img = img * (1 - a) + sg * a
    return img


def _mystery(h, w, rng):
    img = _grad(h, w, [(0, (40, 22, 10)), (0.5, (70, 50, 28)), (1, (30, 22, 14))])
    _glow(img, (w * 0.30, h * 0.18), w * 0.25, (150, 160, 150), 0.7)
    cv2.circle(img, (int(w * 0.30), int(h * 0.18)), int(w * 0.06), (210, 225, 225), -1, cv2.LINE_AA)
    for layer, (shade, base, scale) in enumerate([((60, 48, 30), 0.62, 0.7), ((40, 32, 20), 0.72, 0.9), ((18, 14, 8), 0.84, 1.2)]):
        x = -50
        while x < w + 50:
            th = rng.uniform(0.22, 0.42) * h * scale
            tw = th * 0.32
            yb = h * base
            pts = np.array([[x, yb], [x + tw / 2, yb - th], [x + tw, yb]], np.int32)
            cv2.fillPoly(img, [pts], shade)
            x += tw * rng.uniform(0.45, 0.9)
        cv2.rectangle(img, (0, int(h * base)), (w, h), shade, -1)
        fog = np.zeros((h, w), np.float32)
        cv2.rectangle(fog, (0, int(h * (base - 0.05))), (w, int(h * (base + 0.03))), 1.0, -1)
        fog = cv2.GaussianBlur(fog, (0, 0), h * 0.03)
        img += fog[..., None] * np.array([70, 70, 60], np.float32) * 0.6
    _vignette(img, 0.6)
    return img


def _studio(h, w, rng):
    img = _grad(h, w, [(0, (34, 20, 26)), (1, (16, 10, 14))])
    for i, col in enumerate([(255, 80, 160), (255, 160, 60)]):     # LED strips
        y = int(h * (0.16 + i * 0.30))
        _glow(img, (w * 0.5, y), w * 0.55, tuple(c * 0.35 for c in col), 0.8)
        cv2.line(img, (0, y), (w, y), col, max(3, h // 300), cv2.LINE_AA)
    for k in range(3):                                             # shelves
        y = int(h * (0.30 + k * 0.13))
        cv2.rectangle(img, (int(w * 0.05), y), (int(w * 0.40), y + 8), (50, 40, 46), -1)
        cv2.rectangle(img, (int(w * 0.60), y), (int(w * 0.95), y + 8), (50, 40, 46), -1)
        for sx in (0.06, 0.61):
            x = w * sx
            while x < w * (sx + 0.32):
                bw = rng.uniform(0.015, 0.04) * w
                bh = rng.uniform(0.04, 0.09) * h
                c = tuple(int(v) for v in rng.uniform(40, 120, 3))
                cv2.rectangle(img, (int(x), int(y - bh)), (int(x + bw), y), c, -1)
                x += bw + 3
    _vignette(img, 0.55)
    return img


PLATES = {"conspiracy": _conspiracy, "banned": _banned, "anime": _anime, "grandline": _grandline,
          "cinema": _cinema, "neon": _neon, "mystery": _mystery, "studio": _studio}


# ───────────────────────────── live set ─────────────────────────────

class Set:
    def __init__(self, style: str, w: int, h: int, seed: int = 0, defocus: float = 2.2):
        if style not in PLATES:
            style = "studio"
        self.style, self.w, self.h = style, w, h
        self.accent, self.ink, _ = STYLES[style]
        self.rng = np.random.default_rng(seed)
        pw, ph = int(w * (1 + MARGIN)), int(h * (1 + MARGIN))
        plate = PLATES[style](ph, pw, self.rng)
        plate = np.clip(plate, 0, 255).astype(np.uint8)
        if defocus:
            plate = cv2.GaussianBlur(plate, (0, 0), defocus * w / 1080)
        self.plate = plate
        self.pw, self.ph = pw, ph
        r = random.Random(seed)
        self.drift = (r.choice([-1, 1]) * r.uniform(0.3, 0.6), r.choice([-1, 1]) * r.uniform(0.2, 0.5))
        self.parts = self._particles(r)
        self._static = [cv2.cvtColor(cv2.resize(np.random.default_rng(i).integers(0, 255, (h // 6, w // 6), dtype=np.uint8),
                                                (w, h), interpolation=cv2.INTER_NEAREST), cv2.COLOR_GRAY2BGR)
                        for i in range(4)] if style == "banned" else None

    def _particles(self, r):
        kind = {"anime": "petal", "grandline": "spark", "cinema": "dust", "conspiracy": "dust",
                "mystery": "firefly", "studio": "bokeh", "neon": "none", "banned": "none"}[self.style]
        n = {"petal": 26, "spark": 40, "dust": 50, "firefly": 22, "bokeh": 14, "none": 0}[kind]
        out = []
        for _ in range(n):
            out.append(dict(kind=kind, x=r.uniform(0, self.w), y=r.uniform(0, self.h),
                            vx=r.uniform(-20, 20), vy=r.uniform(10, 60) if kind == "petal" else r.uniform(-12, 12),
                            s=r.uniform(3, 9) * self.w / 1080, ph=r.uniform(0, 6.28)))
        return out

    def frame(self, t: float) -> np.ndarray:
        mx, my = self.pw - self.w, self.ph - self.h
        cx = mx / 2 + math.sin(t * 0.07 + 1) * mx * 0.45 * self.drift[0]
        cy = my / 2 + math.cos(t * 0.05) * my * 0.45 * self.drift[1]
        z = 1.0 + 0.02 * math.sin(t * 0.09)
        M = np.float32([[z, 0, -cx * z - (z - 1) * self.w / 2], [0, z, -cy * z - (z - 1) * self.h / 2]])
        f = cv2.warpAffine(self.plate, M, (self.w, self.h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
        if self.style == "neon":
            self._grid(f, t)
        if self._static is not None:
            f = cv2.addWeighted(f, 0.93, self._static[int(t * 12) % 4], 0.07, 0)
        self._draw_particles(f, t)
        return f

    def _grid(self, f, t):
        h, w = self.h, self.w
        hz = int(h * 0.55)
        f[hz:] = (f[hz:] * 0.25).astype(np.uint8)
        col = (230, 80, 255)
        for k in range(-12, 13):
            x_far = w / 2 + k * w * 0.05
            x_near = w / 2 + k * w * 0.45
            cv2.line(f, (int(x_far), hz), (int(x_near), h), col, 2, cv2.LINE_AA)
        off = (t * 0.6) % 1.0
        for k in range(14):
            p = ((k + off) / 14) ** 2.2
            y = int(hz + p * (h - hz))
            cv2.line(f, (0, y), (w, y), (255, 220, 60), max(1, int(1 + 3 * p)), cv2.LINE_AA)

    def _draw_particles(self, f, t):
        for p in self.parts:
            x = (p["x"] + p["vx"] * t) % self.w
            y = (p["y"] + p["vy"] * t) % self.h
            k, s = p["kind"], p["s"]
            if k == "petal":
                a = t * 2 + p["ph"]
                cv2.ellipse(f, (int(x), int(y)), (int(s * 1.6), int(s * 0.9)), math.degrees(a), 0, 360, (200, 170, 255), -1, cv2.LINE_AA)
            elif k == "spark":
                b = 0.5 + 0.5 * math.sin(t * 6 + p["ph"])
                if y > self.h * 0.55 and b > 0.6:
                    cv2.circle(f, (int(x), int(y)), max(1, int(s * 0.4)), (200, 240, 255), -1, cv2.LINE_AA)
            elif k == "dust":
                cv2.circle(f, (int(x), int(y)), max(1, int(s * 0.3)), (150, 170, 190), -1, cv2.LINE_AA)
            elif k == "firefly":
                b = 0.5 + 0.5 * math.sin(t * 3 + p["ph"])
                if b > 0.3:
                    cv2.circle(f, (int(x), int(y)), max(2, int(s * 0.6 * b)), (120, 255, 220), -1, cv2.LINE_AA)
            elif k == "bokeh":
                ov = f.copy()
                cv2.circle(ov, (int(x), int(y)), int(s * 6), (200, 140, 255), -1, cv2.LINE_AA)
                cv2.addWeighted(ov, 0.10, f, 0.90, 0, dst=f)
