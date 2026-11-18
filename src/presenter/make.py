"""Render a presenter video from a script JSON.

    models/avatar/venv/Scripts/python -m src.presenter.make assets/presenter/scripts/<slug>.json
        [--seconds 12]   render only the first N seconds (quick look)
        [--long]         force 16:9 long-form layout

Script format (assets/presenter/scripts/*.json):
{
  "title": "...", "format": "short" | "long", "bg": "<set>", "chip": "BANNED EPISODE",
  "beats": [{"say": "...", "card": {"kicker": "", "big": "", "sub": ""}, "bg": "<set>", "zoom": true}],
  "description": "...", "tags": [...], "sources": [...]
}
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import subprocess
from pathlib import Path

import cv2
import numpy as np
import soundfile as sf

from src.common import OUT, log, slugify
from src.presenter import avatar, overlay
from src.presenter.sets import STYLES, Set

FPS = avatar.FPS
SR = 44100
GAP = 0.16
DISCLOSURE = ("Voice and lip movement in this video are AI-generated from the creator's own "
              "face and voice recordings.")


# ───────────────────────────── voice track ─────────────────────────────

def _resample(y, sr, to=SR):
    if sr == to:
        return y
    import librosa
    return librosa.resample(y, orig_sr=sr, target_sr=to)


def voice_track(beats, work: Path, speed: float):
    """Generate (or reuse) each beat's audio; return full track + beat timings."""
    vdir = work / "voice"
    vdir.mkdir(parents=True, exist_ok=True)
    parts, timings, t = [], [], 0.0
    for i, b in enumerate(beats):
        key = hashlib.sha1(f"{b['say']}|{b.get('speed', speed)}".encode()).hexdigest()[:12]
        p = vdir / f"{i:03d}_{key}.wav"
        if not p.exists():
            log(f"  voice {i + 1}/{len(beats)}")
            y, sr = avatar.speak(b["say"], speed=b.get("speed", speed), seed=7 + i)
            sf.write(p, _resample(y, sr), SR)
        y, _ = sf.read(p, dtype="float32")
        gap = np.zeros(int(SR * b.get("pause", GAP)), np.float32)
        timings.append((t, t + len(y) / SR))
        parts += [y, gap]
        t += (len(y) + len(gap)) / SR
    avatar.free_voice()
    return np.concatenate(parts), timings


# ───────────────────────────── sound design ─────────────────────────────

def _whoosh(rng, dur=0.42):
    n = int(SR * dur)
    noise = rng.normal(0, 1, n).astype(np.float32)
    env = np.sin(np.linspace(0, math.pi, n)) ** 2
    from scipy.signal import butter, sosfilt
    out = np.zeros(n, np.float32)
    for k, f in enumerate(np.linspace(400, 3200, 8)):      # rising band sweep
        seg = slice(k * n // 8, (k + 1) * n // 8 + n // 16)
        sos = butter(2, [f * 0.7, f * 1.3], btype="band", fs=SR, output="sos")
        out[seg] += sosfilt(sos, noise[seg])[: len(out[seg])]
    return out * env * 0.22


def _pop(dur=0.09):
    t = np.arange(int(SR * dur)) / SR
    return (np.sin(2 * math.pi * (900 - 4000 * t) * t) * np.exp(-t * 45) * 0.25).astype(np.float32)


def mix(voice, timings, beats, work: Path, seed: int):
    from src import music
    dur = len(voice) / SR + 0.6
    total = np.zeros(int(SR * dur), np.float32)
    total[: len(voice)] += voice
    rng = np.random.default_rng(seed)
    w, p = _whoosh(rng), _pop()
    for i, ((s, _), b) in enumerate(zip(timings, beats)):
        a = int(max(0, s - 0.18) * SR)
        if i and b.get("card"):
            total[a:a + len(w)] += w[: len(total) - a]
        elif b.get("card"):
            total[int(s * SR):int(s * SR) + len(p)] += p[: len(total) - int(s * SR)]
    try:
        m = music.get_music(dur, work, seed)
        y, sr = sf.read(m["path"], dtype="float32", always_2d=True)
        y = _resample(y.mean(1), sr)
        y = np.resize(y, len(total))
        env = np.abs(voice)
        k = int(SR * 0.25)
        from scipy.ndimage import uniform_filter1d
        env = uniform_filter1d(env, k)                        # O(n) moving average
        env = np.pad(env, (0, len(total) - len(env)))
        duck = 0.10 - 0.06 * np.clip(env / (env.max() + 1e-9) * 3, 0, 1)   # ~-20 dB, ducks under speech
        fade = np.minimum(1, np.minimum(np.arange(len(y)) / SR / 0.8, (len(y) - np.arange(len(y))) / SR / 1.2))
        total += y * duck * fade
    except Exception as e:  # noqa: BLE001
        log(f"  music skipped: {e}")
    total /= max(1.0, np.abs(total).max() / 0.95)
    path = work / "mix.wav"
    sf.write(path, total, SR)
    return path


# ───────────────────────────── layout ─────────────────────────────

class Layout:
    """Where the presenter sits. Base clip is cut at the chest, so the bottom edge stays on the frame edge."""

    def __init__(self, meta: dict, long: bool):
        self.long = long
        self.W, self.H = (1920, 1080) if long else (1080, 1920)
        x0, y0, x1, y1 = meta["crop"]
        b = np.array(meta["boxes"]).mean(0)                  # average face box in base coords
        fcx, fcy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        if long:
            s = self.H * 0.94 / (y1 - y0)
            face_x = self.W * 0.71
        else:
            s = (self.H * 0.31) / (y1 - fcy)                   # face centre ~69% down: tight face-cam
            face_x = self.W / 2
        self.s = s
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1
        self.px = face_x - (fcx - x0) * s                     # output position of crop's top-left
        self.py = self.H - (y1 - y0) * s
        self.face = (face_x, self.py + (fcy - y0) * s)
        self.face_top = self.py + (b[1] - y0) * s
        self.face_bot = self.py + (b[3] - y0) * s
        # visible output rect and the base rect that fills it
        self.ox0, self.oy0 = int(max(0, self.px)), int(max(0, self.py))
        self.ox1, self.oy1 = int(min(self.W, self.px + (x1 - x0) * s)), self.H
        self.bx0 = x0 + (self.ox0 - self.px) / s
        self.bx1 = x0 + (self.ox1 - self.px) / s
        self.by0 = y0 + (self.oy0 - self.py) / s
        if long:
            self.card_x, self.card_w = int(self.W * 0.045), int(self.W * 0.47)
            self.card_y, self.card_max_h = int(self.H * 0.20), int(self.H * 0.55)
            self.chip_xy = (int(self.W * 0.045), int(self.H * 0.07))
            self.cap_cx, self.cap_y, self.cap_w, self.cap_size = int(self.W * 0.28), int(self.H * 0.83), int(self.W * 0.50), 84
        else:
            self.chip_xy = None
            self.cap_cx, self.cap_w, self.cap_size = self.W // 2, int(self.W * 0.88), 100
            # captions sit just above the forehead; cards fill the space above them
            self.cap_y = int(self.face_top - 70)
            self.card_x, self.card_w = int(self.W * 0.06), int(self.W * 0.88)
            self.card_y = 150
            self.card_max_h = int(self.cap_y - 95 - self.card_y)


# ───────────────────────────── compositing ─────────────────────────────

def _person_lut():
    x = np.arange(256, dtype=np.float32) / 255.0
    y = x ** 0.93                                            # lift the face a little
    y = y + 0.06 * np.sin((y - 0.5) * math.pi) * 0.5          # gentle S-curve
    return np.clip(y * 255, 0, 255).astype(np.uint8)


LUT = _person_lut()


def _person(frame, matte, L: Layout):
    """Grade + sharpen at source size (cheap), then scale only the part that shows."""
    bx0, bx1, by0 = int(L.bx0), int(math.ceil(L.bx1)), int(L.by0)
    size = (L.ox1 - L.ox0, L.oy1 - L.oy0)
    src = cv2.LUT(frame[by0:L.y1, bx0:bx1], LUT)
    src = cv2.addWeighted(src, 1.6, cv2.GaussianBlur(src, (0, 0), 1.0), -0.6, 0)
    pf = cv2.resize(src, size, interpolation=cv2.INTER_CUBIC)
    m = cv2.erode(matte[by0:L.y1, bx0:bx1], cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    m = cv2.GaussianBlur(m, (0, 0), 1.0)                     # pull the edge in: drops the white-wall fringe
    pm = cv2.resize(m, size, interpolation=cv2.INTER_LINEAR)
    pm[-8:] = np.maximum(pm[-8:], pm[-9:-8])                 # body is cut at the chest: keep bottom solid
    return pf, pm


def composite(bg, pf, pm, L: Layout, accent):
    """Alpha-composite the presenter. Work is done only on rows that contain the person;
    light wrap (set light spilling over the edges) is computed at quarter size."""
    rows = np.where(pm.max(1) > 3)[0]
    if not len(rows):
        return bg
    r0 = rows[0]
    pf, pm = pf[r0:], pm[r0:]
    dx0, dy0 = L.ox0, L.oy0 + r0
    h, w = pf.shape[:2]
    roi_u8 = bg[dy0:dy0 + h, dx0:dx0 + w]
    small = (max(1, w // 4), max(1, h // 4))
    a_s = cv2.resize(pm, small, interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    edge_s = np.clip(a_s - cv2.erode(a_s, np.ones((3, 3), np.uint8)), 0, 1) * 0.5
    spill_s = cv2.GaussianBlur(cv2.resize(roi_u8, small, interpolation=cv2.INTER_AREA), (0, 0), 2.5)
    tint = cv2.addWeighted(spill_s.astype(np.uint8), 0.85,
                           np.full_like(spill_s, accent, dtype=np.uint8), 0.15, 0)
    edge = cv2.resize(edge_s, (w, h), interpolation=cv2.INTER_LINEAR)
    wrap = cv2.resize(tint, (w, h), interpolation=cv2.INTER_LINEAR)
    p = cv2.blendLinear(wrap, pf, edge, 1.0 - edge)
    a = pm.astype(np.float32) * (1.0 / 255.0)
    bg[dy0:dy0 + h, dx0:dx0 + w] = cv2.blendLinear(p, roi_u8, a, 1.0 - a)
    return bg


def punch(frame, z, center):
    if z <= 1.001:
        return frame
    H, W = frame.shape[:2]
    cx, cy = center
    M = np.float32([[z, 0, cx - z * cx], [0, z, cy - z * cy]])
    return cv2.warpAffine(frame, M, (W, H), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


class Grain:
    def __init__(self, w, h, n=6):
        rng = np.random.default_rng(3)
        self.tiles = [cv2.cvtColor(rng.integers(0, 255, (h, w), dtype=np.uint8), cv2.COLOR_GRAY2BGR) for _ in range(n)]

    def apply(self, f, i, amt=0.03):
        return cv2.addWeighted(f, 1.0, self.tiles[i % len(self.tiles)], amt, -128 * amt)


# ───────────────────────────── build ─────────────────────────────

def build(script_path: Path, seconds: float | None = None, force_long: bool = False) -> Path:
    script = json.loads(Path(script_path).read_text(encoding="utf-8"))
    slug = slugify(script.get("slug") or Path(script_path).stem, 60)
    long = force_long or script.get("format") == "long"
    work = OUT / "presenter" / slug
    work.mkdir(parents=True, exist_ok=True)
    seed = int(hashlib.sha1(slug.encode()).hexdigest()[:6], 16)
    beats = script["beats"]

    meta = avatar.prepare()
    L = Layout(meta, long)
    log(f"Presenter: {slug} ({'long' if long else 'short'}, {len(beats)} beats)")
    voice, timings = voice_track(beats, work, script.get("speed", 1.25))
    if seconds:
        cut = int(seconds * SR)
        voice = voice[:cut]
        keep = [i for i, (s, _) in enumerate(timings) if s < seconds]
        beats, timings = [beats[i] for i in keep], [timings[i] for i in keep]
    audio_path = mix(voice, timings, beats, work, seed)
    dur = len(voice) / SR + 0.6

    # per-beat render plan
    sets: dict[str, Set] = {}
    base_style = script.get("bg", "studio")

    def get_set(name):
        if name not in sets:
            sets[name] = Set(name, L.W, L.H, seed=seed + len(sets))
        return sets[name]

    plan = []
    zoom_flip = False
    for i, (b, (s, e)) in enumerate(zip(beats, timings)):
        style = b.get("bg", base_style)
        z = b.get("zoom")
        if z is None:
            zoom_flip = not zoom_flip if i else False
            z = zoom_flip
        accent, ink, _ = STYLES.get(style, STYLES["studio"])
        card = None
        if b.get("card"):
            card = overlay.card(b["card"], accent, ink, L.card_w, 1.0 if not long else 0.85)
            if card.shape[0] > L.card_max_h > 100:
                card = overlay.scaled(card, L.card_max_h / card.shape[0])
        words = overlay.digits(overlay.words_with_times(b["say"], s, e))
        plan.append(dict(start=s, end=e, style=style, zoom=1.12 if z is True else (z or 1.0),
                         accent=accent, ink=ink, card=card, groups=overlay.groups(words)))
    chip_text = script.get("chip")
    grain = Grain(L.W, L.H)

    out_mp4 = work / f"{slug}.mp4"
    silent = work / "video.mp4"
    cmd = [avatar.ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", f"{L.W}x{L.H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium",
           "-crf", "20", "-maxrate", "14M", "-bufsize", "28M", "-pix_fmt", "yuv420p", str(silent)]
    enc = subprocess.Popen(cmd, stdin=subprocess.PIPE)

    n_total = int(dur * FPS)
    pad_voice = np.concatenate([voice, np.zeros(int(0.6 * SR), np.float32)])
    cover = None
    bi = 0
    last_frame = None
    cuts = [int(round(P["start"] * FPS)) for P in plan]
    gen = avatar.lipsync(pad_voice, SR, meta, avatar.frame_order(meta, n_total + FPS, cuts))
    for fi in range(n_total):
        t = fi / FPS
        try:
            frame, matte, _ = next(gen)
            last_frame = (frame, matte)
        except StopIteration:
            frame, matte = last_frame
        while bi + 1 < len(plan) and t >= plan[bi + 1]["start"] - 0.05:
            bi += 1
        P = plan[bi]
        bg = get_set(P["style"]).frame(t)
        # 0.3 s crossfade when the set changes between beats
        if bi and plan[bi - 1]["style"] != P["style"] and t - P["start"] < 0.3:
            k = max(0.0, (t - P["start"] + 0.05) / 0.35)
            bg = cv2.addWeighted(get_set(plan[bi - 1]["style"]).frame(t), 1 - k, bg, k, 0)
        pf, pm = _person(frame, matte, L)
        f = composite(bg, pf, pm, L, P["accent"])
        # gentle breathing zoom + punch-in on alternate beats (jump-cut feel)
        z = P["zoom"] * (1 + 0.012 * math.sin(t * 0.8))
        f = punch(f, z, L.face)
        if P["card"] is not None:
            sc, al = overlay.pop(t - P["start"])
            if sc > 0:
                c = overlay.scaled(P["card"], sc)
                fy = int(2.5 * math.sin(t * 1.6))
                cx = L.card_x + (P["card"].shape[1] - c.shape[1]) // 2
                cy = L.card_y + (P["card"].shape[0] - c.shape[0]) // 2 + fy
                overlay.paste(f, c, cx, cy, al)
        if chip_text and L.chip_xy:
            overlay.paste(f, overlay.chip(chip_text, P["accent"], P["ink"], 0.9), *L.chip_xy)
        for g in P["groups"]:
            if g[0][1] - 0.02 <= t < g[-1][2] + 0.02:
                act = max(i for i, w in enumerate(g) if w[1] <= t + 0.02) if any(w[1] <= t + 0.02 for w in g) else 0
                cap = overlay.caption(tuple(w[0] for w in g), act, tuple(int(c) for c in P["accent"])
                                      if P["style"] not in ("studio",) else (0, 230, 255), L.cap_size, L.cap_w)
                overlay.paste(f, cap, L.cap_cx - cap.shape[1] // 2, L.cap_y - cap.shape[0] // 2)
                break
        if not long:
            overlay.progress_bar(f, t / dur, P["accent"])
        f = grain.apply(f, fi)
        if cover is None and t >= min(1.0, dur / 3):
            cover = f.copy()
        enc.stdin.write(f.tobytes())
        if fi % 250 == 0:
            log(f"  frame {fi}/{n_total}")
    enc.stdin.close()
    enc.wait()
    gen.close()

    subprocess.run([avatar.ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(silent), "-i", str(audio_path),
                    "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-ar", "48000", "-shortest", str(out_mp4)], check=True)
    if cover is not None:
        cv2.imwrite(str(work / "cover.jpg"), cover, [cv2.IMWRITE_JPEG_QUALITY, 92])
    if long:
        from src.presenter.thumbs import thumbnail
        thumbnail(script, work / "thumbnail.jpg")
    desc = (script.get("description", "").strip() + "\n\n"
            + ("Sources:\n" + "\n".join(f"- {s}" for s in script.get("sources", [])) + "\n\n" if script.get("sources") else "")
            + DISCLOSURE)
    (work / "upload.json").write_text(json.dumps({
        "title": script["title"], "description": desc, "tags": script.get("tags", []),
        "format": "long" if long else "short", "file": str(out_mp4), "altered_content": True,
        "pinned_comment": script.get("pinned_comment", ""),
    }, indent=1, ensure_ascii=False), encoding="utf-8")
    log(f"Done: {out_mp4} ({dur:.1f}s)")
    return out_mp4


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("script", nargs="+")
    ap.add_argument("--seconds", type=float)
    ap.add_argument("--long", action="store_true")
    a = ap.parse_args()
    for s in a.script:
        build(Path(s), a.seconds, a.long)


if __name__ == "__main__":
    main()
