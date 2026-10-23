"""Background music.

If you drop .mp3/.wav/.m4a files into assets/music/, one is chosen at random.
Otherwise a brand-new, copyright-free track is composed for every video
(different key, tempo, chords and groove each time), so there is never a
Content ID claim.
"""
import random

import numpy as np
import soundfile as sf
from scipy.signal import fftconvolve

from .common import ASSETS

SR = 44100

CHORDS = {
    "maj": [0, 4, 7], "min": [0, 3, 7], "maj7": [0, 4, 7, 11],
    "min7": [0, 3, 7, 10], "sus": [0, 5, 7], "add9": [0, 4, 7, 14],
}
PROGRESSIONS = [
    [(0, "maj"), (7, "maj"), (9, "min"), (5, "maj")],
    [(9, "min"), (5, "maj"), (0, "maj"), (7, "maj")],
    [(0, "maj"), (9, "min"), (5, "maj"), (7, "sus")],
    [(0, "maj7"), (5, "maj7"), (9, "min7"), (7, "sus")],
    [(9, "min7"), (2, "min7"), (7, "maj"), (0, "add9")],
    [(5, "maj7"), (7, "maj"), (4, "min7"), (9, "min")],
]
ARP_PATTERNS = [
    [0, 1, 2, 3, 2, 1, 0, 2],
    [0, 2, 1, 3, 0, 2, 1, 3],
    [3, 2, 1, 0, 1, 2, 3, 2],
    [0, 1, 2, 1, 0, 1, 3, 1],
]
MUSIC_STYLES = {
    "future-pop": {"bpms": [100, 104, 108, 112], "grooves": ["full", "full", "light"]},
    "tech-pulse": {"bpms": [92, 96, 100, 104], "grooves": ["full", "light"]},
    "curious-chill": {"bpms": [78, 82, 86, 90], "grooves": ["ambient", "light", "light"]},
    "digital-drive": {"bpms": [108, 112, 116, 120], "grooves": ["full", "full", "light"]},
}


def user_tracks():
    d = ASSETS / "music"
    if not d.exists():
        return []
    return sorted(p for p in d.iterdir() if p.suffix.lower() in {".mp3", ".wav", ".m4a", ".ogg", ".flac"})


def _hz(midi):
    return 440.0 * 2 ** ((midi - 69) / 12)


def _filt(x, lo=None, hi=None):
    n = len(x)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    if hi:
        X *= 1 / np.sqrt(1 + (f / hi) ** 4)
    if lo:
        X *= 1 / np.sqrt(1 + (lo / np.maximum(f, 1)) ** 4)
    return np.fft.irfft(X, n)


def _add(buf, start, sig, gain=1.0):
    i = int(start * SR)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(sig))
    buf[i:j] += sig[: j - i] * gain


def _pad(freq, dur, rng):
    t = np.arange(int(dur * SR)) / SR
    sig = np.zeros_like(t)
    for det in (-0.0018, 0.0, 0.0021):
        ph = rng.uniform(0, 2 * np.pi)
        for k in range(1, 7):
            sig += np.sin(2 * np.pi * freq * (1 + det) * k * t + ph * k) / (k ** 1.4)
    att, rel = 0.45, 0.9
    env = np.minimum(1, t / att) * np.clip((dur - t) / rel, 0, 1)
    return sig * env / 3


def _pluck(freq, dur=0.9):
    t = np.arange(int(dur * SR)) / SR
    env = np.minimum(1, t / 0.004) * np.exp(-t / 0.22)
    return (np.sin(2 * np.pi * freq * t) + 0.35 * np.sin(4 * np.pi * freq * t) * np.exp(-t / 0.1)
            + 0.12 * np.sin(6 * np.pi * freq * t) * np.exp(-t / 0.06)) * env


def _bell(freq, dur=1.6):
    t = np.arange(int(dur * SR)) / SR
    env = np.minimum(1, t / 0.003) * np.exp(-t / 0.5)
    return (np.sin(2 * np.pi * freq * t) + 0.4 * np.sin(2 * np.pi * freq * 2.76 * t) * np.exp(-t / 0.2)) * env


def _bass(freq, dur):
    t = np.arange(int(dur * SR)) / SR
    env = np.minimum(1, t / 0.012) * np.exp(-t / (dur * 0.7))
    return (np.sin(2 * np.pi * freq * t) + 0.25 * np.sin(4 * np.pi * freq * t)) * env


def _kick():
    t = np.arange(int(0.35 * SR)) / SR
    f = 45 + 75 * np.exp(-t / 0.03)
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * np.exp(-t / 0.16)


def _noise_hit(rng, dur, decay):
    t = np.arange(int(dur * SR)) / SR
    return rng.standard_normal(len(t)) * np.exp(-t / decay)


def compose(duration: float, out_path, seed: int):
    rng = np.random.default_rng(seed)
    pr = random.Random(seed)
    style = pr.choice(list(MUSIC_STYLES))
    style_cfg = MUSIC_STYLES[style]
    bpm = pr.choice(style_cfg["bpms"])
    beat = 60 / bpm
    bar = 4 * beat
    root = pr.choice([53, 55, 57, 58, 60, 62])  # F3..D4
    prog = pr.choice(PROGRESSIONS)
    arp = pr.choice(ARP_PATTERNS)
    groove = pr.choice(style_cfg["grooves"])
    n = int((duration + 2.5) * SR)

    pad = np.zeros(n)
    pluck = np.zeros(n)
    bass = np.zeros(n)
    drums = np.zeros(n)
    hats = np.zeros(n)
    bells = np.zeros(n)

    kick = _kick()
    n_bars = int(np.ceil((duration + 2) / bar))
    for b in range(n_bars):
        t0 = b * bar
        off, q = prog[b % len(prog)]
        tones = [root + off + iv for iv in CHORDS[q]]
        tones = [m - 12 if m > root + 14 else m for m in tones]
        for m in tones:
            _add(pad, t0, _pad(_hz(m), bar + 0.9, rng), 0.11)
        # bass
        bnote = root + off - 24 if root + off - 24 >= 33 else root + off - 12
        _add(bass, t0, _bass(_hz(bnote), beat * 1.6), 0.30)
        _add(bass, t0 + 2.5 * beat, _bass(_hz(bnote), beat * 1.2), 0.22)
        # arpeggio from bar 1
        if b >= 1:
            arp_tones = sorted(tones)[:4]
            while len(arp_tones) < 4:
                arp_tones.append(arp_tones[0] + 12)
            for s, idx in enumerate(arp):
                if rng.random() < 0.12:
                    continue
                m = arp_tones[idx % len(arp_tones)] + 12
                swing = 0.03 * beat if s % 2 else 0
                _add(pluck, t0 + s * beat / 2 + swing, _pluck(_hz(m)), 0.13 * (1 if s % 2 == 0 else 0.8))
        # drums from bar 1
        if groove != "ambient" and b >= 1:
            for k in (0, 2):
                _add(drums, t0 + k * beat, kick, 0.42 if groove == "full" else 0.28)
            if groove == "full":
                for k in (1, 3):
                    _add(drums, t0 + k * beat, _filt(_noise_hit(rng, 0.25, 0.07), lo=900, hi=5000), 0.10)
            for s in range(8):
                swing = 0.04 * beat if s % 2 else 0
                _add(hats, t0 + s * beat / 2 + swing, _noise_hit(rng, 0.08, 0.018), 0.05 if s % 2 else 0.035)
        # sparkle bell every 2 bars
        if b % 2 == 1:
            m = root + off + 24 + pr.choice(CHORDS[q][:3])
            _add(bells, t0 + pr.choice([0, 1, 2]) * beat + beat / 2, _bell(_hz(m)), 0.045)

    pad = _filt(pad, lo=120, hi=2200)
    pluck = _filt(pluck, lo=180, hi=6500)
    bass = _filt(bass, hi=400)
    hats = _filt(hats, lo=6500)
    music_dry = pad + pluck + bells

    # simple stereo reverb
    ir_t = np.arange(int(1.9 * SR)) / SR
    irL = rng.standard_normal(len(ir_t)) * np.exp(-ir_t / 0.5)
    irR = rng.standard_normal(len(ir_t)) * np.exp(-ir_t / 0.5)
    irL, irR = _filt(irL, hi=5000), _filt(irR, hi=5000)
    irL /= np.sqrt((irL ** 2).sum())
    irR /= np.sqrt((irR ** 2).sum())
    wetL = fftconvolve(music_dry, irL)[:n]
    wetR = fftconvolve(music_dry, irR)[:n]

    pan = 0.18
    L = pad + pluck * (1 + pan) + bells + bass + drums + hats * (1 - pan) + 0.32 * wetL
    R = pad + pluck * (1 - pan) + bells + bass + drums + hats * (1 + pan) + 0.32 * wetR
    st = np.stack([L, R], axis=1)
    st = np.tanh(st * 1.1)
    st /= np.abs(st).max() + 1e-9
    st *= 0.8
    total = int((duration + 0.2) * SR)
    st = st[:total]
    fi, fo = int(0.25 * SR), int(1.6 * SR)
    st[:fi] *= np.linspace(0, 1, fi)[:, None]
    st[-fo:] *= np.linspace(1, 0, fo)[:, None]
    sf.write(out_path, st.astype(np.float32), SR, subtype="PCM_16")
    return {"path": out_path, "bpm": bpm, "groove": groove, "style": style, "generated": True}


def get_music(duration: float, workdir, seed: int):
    tracks = user_tracks()
    if tracks:
        pick = random.Random(seed).choice(tracks)
        return {"path": pick, "generated": False}
    return compose(duration, workdir / "music.wav", seed)
