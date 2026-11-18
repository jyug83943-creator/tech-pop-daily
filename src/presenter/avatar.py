"""The presenter's face and voice.

prepare()   turns assets/presenter/webcam_ref.mp4 into a cached base clip: 25 fps frames,
            a person matte per frame (rembg) and a smoothed face box per frame (s3fd).
speak()     clones the presenter's voice from assets/presenter/voice_sample.wav (F5-TTS).
lipsync()   drives the base clip with the new audio through Wav2Lip and yields frames
            plus the matching matte, so the background can be swapped later.

Heavy models live in models/avatar/ (gitignored). Run with models/avatar/venv/Scripts/python.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

from src.common import ASSETS, MODELS, log

PRESENTER = ASSETS / "presenter"
AVATAR = MODELS / "avatar"
W2L = AVATAR / "Wav2Lip"
CACHE = AVATAR / "cache"
FPS = 25
IMG = 96          # Wav2Lip face size
MEL_STEP = 16

# Whisper (used once to transcribe the voice sample) shells out to a bare `ffmpeg`.
if (AVATAR / "bin" / "ffmpeg.exe").exists():
    os.environ["PATH"] = str(AVATAR / "bin") + os.pathsep + os.environ.get("PATH", "")


def ffmpeg_exe() -> str:
    from imageio_ffmpeg import get_ffmpeg_exe
    return get_ffmpeg_exe()


def _read_frames(src: Path, vf: str) -> tuple[list[np.ndarray], tuple[int, int]]:
    """Decode a video through an ffmpeg filter into BGR frames."""
    probe = cv2.VideoCapture(str(src))
    w, h = int(probe.get(cv2.CAP_PROP_FRAME_WIDTH)), int(probe.get(cv2.CAP_PROP_FRAME_HEIGHT))
    probe.release()
    cmd = [ffmpeg_exe(), "-loglevel", "error", "-i", str(src), "-vf", vf,
           "-f", "rawvideo", "-pix_fmt", "bgr24", "-"]
    raw = subprocess.run(cmd, stdout=subprocess.PIPE, check=True).stdout
    n = len(raw) // (w * h * 3)
    arr = np.frombuffer(raw, np.uint8)[: n * w * h * 3].reshape(n, h, w, 3)
    return [f.copy() for f in arr], (w, h)


# ───────────────────────────── base clip ─────────────────────────────

def _grade(frame: np.ndarray) -> np.ndarray:
    """Webcam clip is flat and over-bright: add contrast, warmth and a little bite."""
    f = frame.astype(np.float32) / 255.0
    f = np.clip((f - 0.5) * 1.18 + 0.47, 0, 1)                 # contrast, slight darken
    f = f ** 1.08                                              # deepen mids
    f[..., 2] *= 1.04; f[..., 0] *= 0.96                       # warm (BGR)
    g = f.mean(axis=2, keepdims=True)
    f = np.clip(g + (f - g) * 1.15, 0, 1)                      # saturation
    out = (f * 255).astype(np.uint8)
    blur = cv2.GaussianBlur(out, (0, 0), 2.0)
    return cv2.addWeighted(out, 1.35, blur, -0.35, 0)          # unsharp


def _face_boxes(frames: list[np.ndarray]) -> np.ndarray:
    sys.path.insert(0, str(W2L))
    import torch
    import face_detection  # Wav2Lip's s3fd wrapper
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    det = face_detection.FaceAlignment(face_detection.LandmarksType._2D, flip_input=False, device=dev)
    rects, bs = [], 8
    for i in range(0, len(frames), bs):
        rects.extend(det.get_detections_for_batch(np.array(frames[i:i + bs])))
    del det
    torch.cuda.empty_cache()
    boxes, last = [], None
    for r in rects:
        if r is None:
            r = last
        if r is None:
            continue
        last = r
        boxes.append(r[:4])
    while len(boxes) < len(frames):          # leading misses: copy first hit
        boxes.insert(0, boxes[0])
    b = np.array(boxes, dtype=np.float32)
    k = 7                                     # temporal smoothing kills box jitter
    pad = np.pad(b, ((k // 2, k // 2), (0, 0)), mode="edge")
    return np.stack([pad[i:i + k].mean(0) for i in range(len(b))])


def _mattes(frames: list[np.ndarray]) -> list[np.ndarray]:
    from rembg import new_session, remove
    sess = new_session("u2net_human_seg")
    out = []
    for i, f in enumerate(frames):
        rgba = remove(cv2.cvtColor(f, cv2.COLOR_BGR2RGB), session=sess, post_process_mask=True)
        out.append(np.asarray(rgba)[..., 3].copy())
        if i % 50 == 0:
            log(f"  matte {i}/{len(frames)}")
    # temporal blend to stop edge shimmer
    sm = []
    for i in range(len(out)):
        a = out[max(0, i - 1)].astype(np.float32)
        b = out[i].astype(np.float32)
        c = out[min(len(out) - 1, i + 1)].astype(np.float32)
        sm.append(np.clip(0.25 * a + 0.5 * b + 0.25 * c, 0, 255).astype(np.uint8))
    return sm


def _settings() -> dict:
    p = PRESENTER / "presenter.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _plates(frames: list[np.ndarray], boxes: np.ndarray, zones: list[dict]) -> list[np.ndarray]:
    """Clean picture of each static prop: median of the frames where the head is farthest from it."""
    out = []
    for z in zones:
        cx = z["circle"][0]
        centers = (boxes[:, 0] + boxes[:, 2]) / 2
        far = np.argsort(-np.abs(centers - cx))[: max(8, len(frames) // 8)]
        out.append(np.median(np.stack([frames[i] for i in far]), 0).astype(np.float32))
    return out


def _exclude(frame: np.ndarray, matte: np.ndarray, zones: list[dict], plates: list[np.ndarray]) -> np.ndarray:
    """Remove static props the segmenter glued to the person (e.g. a wall clock behind the head).

    zone {"circle": [x, y, r], "pad": px}: inside the circle a pixel stays "person" only where it
    differs from the prop's clean plate (moving hair does, the static clock doesn't).
    """
    if not zones:
        return matte
    h, w = matte.shape
    out = matte.astype(np.float32)
    yy, xx = np.mgrid[:h, :w]
    for z, plate in zip(zones, plates):
        cx, cy, r = z["circle"]
        r = r + z.get("pad", 10)
        zone = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2) < r
        diff = np.abs(frame.astype(np.float32) - plate).mean(2)
        thr = z.get("diff", 24)
        person = np.clip((diff - thr * 0.6) / (thr * 0.8), 0, 1).astype(np.float32)
        person = cv2.morphologyEx(person, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        person = cv2.GaussianBlur(person, (0, 0), 1.5)
        out[zone] *= person[zone]
        # close small bites where hair happened to match the plate
        closed = cv2.morphologyEx(out, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13)))
        out[zone] = closed[zone]
    out = np.clip(out, 0, 255).astype(np.uint8)
    # fill holes fully enclosed by the person
    bg = (out < 128).astype(np.uint8)
    n, lab = cv2.connectedComponents(bg)
    edge = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])))
    holes = ~np.isin(lab, list(edge)) & (bg > 0)
    out[holes] = 255
    return out


def _body(raw: list[np.ndarray], boxes: np.ndarray) -> tuple[np.ndarray, int]:
    """One steady torso shape for everything below the chin.

    A light shirt against a light wall makes the segmenter lose a shoulder differently each frame
    (flicker, white blobs). The torso barely moves, so: take a high percentile of all mattes,
    mirror the cleaner side across the face centre, and use that shape below the neck.
    """
    stack = np.stack(raw[:: max(1, len(raw) // 80)]).astype(np.float32)
    b = np.percentile(stack, 70, axis=0) > 128
    cx = float(np.median((boxes[:, 0] + boxes[:, 2]) / 2))
    neck = int(np.median(boxes[:, 3]))
    h, w = b.shape
    side = _settings().get("clean_shoulder", "right")
    xr = np.full(h, np.nan)
    for y in range(neck, h):
        xs = np.where(b[y])[0]
        xs = xs[xs > cx] if side == "right" else xs[xs < cx]
        if len(xs):
            xr[y] = (xs.max() - cx) if side == "right" else (cx - xs.min())
    ok = ~np.isnan(xr)
    half = np.interp(np.arange(h), np.where(ok)[0], xr[ok]) if ok.any() else np.full(h, w * 0.25)
    half = np.maximum.accumulate(half[neck:])                 # shoulders only widen going down
    half = np.convolve(np.pad(half, 15, mode="edge"), np.ones(31) / 31, mode="valid")
    body = np.zeros((h, w), np.uint8)
    xx = np.arange(w)
    for i, y in enumerate(range(neck, h)):
        m = half[i] + 60                                       # generous: colour decides the edge
        body[y, (xx >= cx - m) & (xx <= cx + m)] = 255
    return body, neck


def _with_body(m: np.ndarray, frame: np.ndarray, body: np.ndarray, neck: int) -> np.ndarray:
    """Below the chin, decide person vs wall by colour inside the torso region:
    the wall is bright warm cream (B < R), a light shirt is cooler or darker."""
    f = frame.astype(np.int16)
    lum = f.mean(2)
    wall = (lum > 228) & ((f[..., 0] - f[..., 2]) < -3)
    torso = ((body > 0) & ~wall).astype(np.uint8)
    torso = cv2.morphologyEx(torso, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    torso = cv2.morphologyEx(torso, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
    n, lab = cv2.connectedComponents(torso)
    keep = set(np.unique(lab[-1])) - {0}                     # must touch the bottom edge
    torso = np.isin(lab, list(keep))
    # smooth contour: per-row outer edges, shoulders only widen going down, then moving average
    h, w = torso.shape
    rows = np.arange(neck, h)
    xl = np.full(len(rows), np.nan); xr = np.full(len(rows), np.nan)
    for i, y in enumerate(rows):
        xs = np.where(torso[y])[0]
        if len(xs):
            xl[i], xr[i] = xs.min(), xs.max()
    sm = np.zeros((h, w), np.float32)
    ok = ~np.isnan(xl)
    if ok.sum() > 10:
        idx = np.arange(len(rows))
        xl = np.minimum.accumulate(np.interp(idx, idx[ok], xl[ok]))
        xr = np.maximum.accumulate(np.interp(idx, idx[ok], xr[ok]))
        k = 41
        xl = np.convolve(np.pad(xl, k // 2, mode="edge"), np.ones(k) / k, mode="valid")
        xr = np.convolve(np.pad(xr, k // 2, mode="edge"), np.ones(k) / k, mode="valid")
        xx = np.arange(w)
        for i, y in enumerate(rows):
            sm[y] = ((xx >= xl[i]) & (xx <= xr[i]))
    torso = cv2.GaussianBlur(sm * 255, (0, 0), 1.5)
    ramp = np.clip((np.arange(m.shape[0], dtype=np.float32) - neck) / 50.0, 0, 1)[:, None]
    out = m.astype(np.float32) * (1 - ramp) + torso * ramp
    return np.clip(out, 0, 255).astype(np.uint8)


def clean_mattes() -> None:
    """Re-apply presenter.json fixes to the cached raw mattes (cheap; no re-segmentation)."""
    zones = [z for z in _settings().get("exclude", []) if "circle" in z]
    meta = json.loads((CACHE / "meta.json").read_text())
    names = sorted((CACHE / "mattes_raw").glob("*.png"))
    frames = [cv2.imread(str(CACHE / "frames" / p.name)) for p in names]
    raw = [cv2.imread(str(p), cv2.IMREAD_GRAYSCALE) for p in names]
    boxes = np.array(meta["boxes"])
    plates = _plates(frames, boxes, zones)
    body, neck = _body(raw, boxes)
    (CACHE / "mattes").mkdir(exist_ok=True)
    for p, f, m in zip(names, frames, raw):
        cv2.imwrite(str(CACHE / "mattes" / p.name), _with_body(_exclude(f, m, zones, plates), f, body, neck))


def prepare(src: Path | None = None, force: bool = False) -> dict:
    """Build the cached base clip once. Returns meta."""
    src = src or PRESENTER / "webcam_ref.mp4"
    meta_path = CACHE / "meta.json"
    if meta_path.exists() and not force:
        meta = json.loads(meta_path.read_text())
        if meta.get("src_mtime") == src.stat().st_mtime:
            return meta
    log(f"Presenter: preparing base clip from {src.name}")
    frames, _ = _read_frames(src, f"fps={FPS}")
    frames = [_grade(f) for f in frames]
    log(f"  {len(frames)} frames, detecting face")
    boxes = _face_boxes(frames)
    log("  cutting out the presenter")
    raw = _mattes(frames)
    (CACHE / "mattes_raw").mkdir(parents=True, exist_ok=True)
    for i, m in enumerate(raw):
        cv2.imwrite(str(CACHE / "mattes_raw" / f"{i:05d}.png"), m)
    zones = [z for z in _settings().get("exclude", []) if "circle" in z]
    plates = _plates(frames, boxes, zones)
    body, neck = _body(raw, boxes)
    mattes = [_with_body(_exclude(f, m, zones, plates), f, body, neck) for f, m in zip(frames, raw)]
    # crop that holds the person in every frame (union of matte bounds + margin)
    ys, xs = [], []
    for m in mattes:
        yy, xx = np.where(m > 40)
        if len(xx):
            xs += [xx.min(), xx.max()]; ys += [yy.min(), yy.max()]
    h, w = frames[0].shape[:2]
    x0, x1 = max(0, min(xs) - 30), min(w, max(xs) + 30)
    y0 = max(0, min(ys) - 30)
    crop = [int(x0), int(y0), int(x1), int(h)]
    (CACHE / "frames").mkdir(parents=True, exist_ok=True)
    (CACHE / "mattes").mkdir(parents=True, exist_ok=True)
    for i, (f, m) in enumerate(zip(frames, mattes)):
        cv2.imwrite(str(CACHE / "frames" / f"{i:05d}.png"), f)
        cv2.imwrite(str(CACHE / "mattes" / f"{i:05d}.png"), m)
    meta = {"n": len(frames), "fps": FPS, "w": w, "h": h, "crop": crop,
            "boxes": boxes.round(1).tolist(), "src_mtime": src.stat().st_mtime}
    meta_path.write_text(json.dumps(meta))
    log(f"  base ready: {len(frames)} frames, person crop {crop}")
    return meta


def pingpong(n: int, start: int = 0) -> list[int]:
    """Forward then backward, so a short clip loops with no jump."""
    return [start + i for i in list(range(n)) + list(range(n - 2, 0, -1))]


def segments(meta: dict) -> list[list[int]]:
    """Usable stretches of the base clip (presenter.json "keep": [[first, last], ...]), each as a ping-pong loop.
    Leave out moments where a hand covers the mouth or the camera is still settling."""
    keep = _settings().get("keep") or [[0, meta["n"] - 1]]
    out = []
    for a, b in keep:
        a, b = max(0, a), min(meta["n"] - 1, b)
        if b - a >= 10:
            out.append(pingpong(b - a + 1, a))
    return out or [pingpong(meta["n"])]


def frame_order(meta: dict, n_frames: int, cut_frames: list[int]) -> list[int]:
    """Base frame for every output frame. Switches stretch at each cut (beat change),
    so the jump lands where the edit already punches in: it reads as a camera cut."""
    segs = segments(meta)
    cursor = [0] * len(segs)
    cuts = set(cut_frames)
    si, order = 0, []
    for i in range(n_frames):
        if i in cuts and i:
            si = (si + 1) % len(segs)
        s = segs[si]
        order.append(s[cursor[si] % len(s)])
        cursor[si] += 1
    return order


# ───────────────────────────── voice ─────────────────────────────

_TTS = None


def _tts():
    global _TTS
    if _TTS is None:
        import soundfile as sf
        import torch
        import torchaudio

        def _sf_load(path, *a, **k):          # torchaudio>=2.9 needs torchcodec + shared FFmpeg; soundfile is enough
            y, sr = sf.read(str(path), dtype="float32", always_2d=True)
            return torch.from_numpy(y.T.copy()), sr
        torchaudio.load = _sf_load
        from f5_tts.api import F5TTS
        _TTS = F5TTS(model="F5TTS_v1_Base")
    return _TTS


def ref_voice() -> tuple[Path, str]:
    """Reference clip + its transcript (transcribed once, editable by hand)."""
    wav = PRESENTER / "voice_sample.wav"
    txt = PRESENTER / "voice_sample.txt"
    if not txt.exists():
        log("  transcribing voice sample (once)")
        txt.write_text(_tts().transcribe(str(wav)).strip(), encoding="utf-8")
    return wav, txt.read_text(encoding="utf-8").strip()


def trim_silence(y: np.ndarray, sr: int, thr_db: float = -42, keep: float = 0.04) -> np.ndarray:
    win = int(sr * 0.02)
    if len(y) < win * 3:
        return y
    frames = len(y) // win
    e = np.sqrt((y[: frames * win].reshape(frames, win) ** 2).mean(1) + 1e-12)
    db = 20 * np.log10(e / (np.abs(y).max() + 1e-9))
    on = np.where(db > thr_db)[0]
    if not len(on):
        return y
    a = max(0, on[0] * win - int(keep * sr))
    b = min(len(y), (on[-1] + 1) * win + int(keep * sr))
    return y[a:b]


def speak(text: str, speed: float = 1.25, seed: int = 7) -> tuple[np.ndarray, int]:
    """Cloned voice for one beat. Returns mono float32 + sample rate."""
    ref, ref_text = ref_voice()
    wav, sr, _ = _tts().infer(ref_file=str(ref), ref_text=ref_text, gen_text=text,
                              speed=speed, seed=seed, show_info=lambda *a, **k: None,
                              progress=None)
    y = trim_silence(np.asarray(wav, np.float32), sr)
    return y, sr


def free_voice():
    global _TTS
    _TTS = None
    import gc, torch
    gc.collect()
    torch.cuda.empty_cache()


# ───────────────────────────── lip-sync ─────────────────────────────

def _mel_chunks(wav16: np.ndarray, n_frames: int) -> list[np.ndarray]:
    sys.path.insert(0, str(W2L))
    import audio as w2l_audio
    mel = w2l_audio.melspectrogram(wav16)
    chunks, mult = [], 80.0 / FPS
    for i in range(n_frames):
        s = int(i * mult)
        if s + MEL_STEP > mel.shape[1]:
            chunks.append(mel[:, mel.shape[1] - MEL_STEP:])
        else:
            chunks.append(mel[:, s:s + MEL_STEP])
    return chunks


def _load_w2l():
    sys.path.insert(0, str(W2L))
    import torch
    from models import Wav2Lip
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    ck = torch.load(W2L / "checkpoints" / "wav2lip_gan.pth", map_location=dev, weights_only=True)
    m = Wav2Lip()
    m.load_state_dict({k.replace("module.", ""): v for k, v in ck["state_dict"].items()})
    return m.to(dev).eval(), dev


@lru_cache(maxsize=256)
def _blend_mask(h: int, w: int) -> np.ndarray:
    """Soft mask over the lower face so the generated mouth melts into the real face."""
    m = np.zeros((h, w), np.float32)
    cv2.ellipse(m, (w // 2, int(h * 0.70)), (int(w * 0.40), int(h * 0.30)), 0, 0, 360, 1.0, -1)
    k = max(3, (min(h, w) // 6) | 1)
    return cv2.GaussianBlur(m, (k, k), 0)[..., None]


def lipsync(wav: np.ndarray, sr: int, meta: dict, order: list[int] | None = None, batch: int = 32):
    """Yield (frame_bgr, matte, base_index) for every video frame of the audio, at 25 fps.
    order: base frame per output frame (see frame_order); default loops the usable stretches."""
    import librosa
    import torch
    wav16 = librosa.resample(wav, orig_sr=sr, target_sr=16000) if sr != 16000 else wav
    wav16 = wav16 + np.random.default_rng(0).normal(0, 1e-5, len(wav16)).astype(np.float32)
    n_frames = int(np.ceil(len(wav16) / 16000 * FPS))
    mels = _mel_chunks(wav16, n_frames)
    if order is None:
        order = frame_order(meta, n_frames, [])
    boxes = np.array(meta["boxes"])
    model, dev = _load_w2l()
    cache_f, cache_m = {}, {}

    def base(idx):
        if idx not in cache_f:
            if len(cache_f) > 400:
                cache_f.clear(); cache_m.clear()
            cache_f[idx] = cv2.imread(str(CACHE / "frames" / f"{idx:05d}.png"))
            cache_m[idx] = cv2.imread(str(CACHE / "mattes" / f"{idx:05d}.png"), cv2.IMREAD_GRAYSCALE)
        return cache_f[idx], cache_m[idx]

    for b0 in range(0, n_frames, batch):
        ids = [order[min(i, len(order) - 1)] for i in range(b0, min(n_frames, b0 + batch))]
        faces, coords = [], []
        for idx in ids:
            f, _ = base(idx)
            x1, y1, x2, y2 = boxes[idx]
            y2 = min(f.shape[0], y2 + 12)    # Wav2Lip default pad under the chin
            x1, y1, x2, y2 = int(x1), int(y1), int(x2), int(y2)
            coords.append((x1, y1, x2, y2))
            faces.append(cv2.resize(f[y1:y2, x1:x2], (IMG, IMG)))
        faces = np.asarray(faces)
        masked = faces.copy(); masked[:, IMG // 2:] = 0
        img = np.concatenate((masked, faces), axis=3) / 255.0
        mel = np.asarray(mels[b0:b0 + len(ids)])[..., None]
        with torch.no_grad():
            pred = model(torch.FloatTensor(mel.transpose(0, 3, 1, 2)).to(dev),
                         torch.FloatTensor(img.transpose(0, 3, 1, 2)).to(dev))
        pred = (pred.cpu().numpy().transpose(0, 2, 3, 1) * 255.0).clip(0, 255).astype(np.uint8)
        for p, idx, (x1, y1, x2, y2) in zip(pred, ids, coords):
            f, m = base(idx)
            out = f.copy()
            w, h = x2 - x1, y2 - y1
            p = cv2.resize(p, (w, h), interpolation=cv2.INTER_CUBIC)
            blur = cv2.GaussianBlur(p, (0, 0), 1.2)
            p = cv2.addWeighted(p, 1.6, blur, -0.6, 0)          # recover detail lost at 96 px
            msk = _blend_mask(h, w)
            roi = out[y1:y2, x1:x2].astype(np.float32)
            out[y1:y2, x1:x2] = (roi * (1 - msk) + p.astype(np.float32) * msk).astype(np.uint8)
            yield out, m, idx
    del model
    torch.cuda.empty_cache()
