"""Narration-led whooshes, reveal chimes and a level-locked mix for cartoon edits."""
import importlib.util
import json
import re

import numpy as np
import soundfile as sf

from .common import ASSETS, run


def _peak(clip, level):
    top = float(np.abs(clip).max()) if len(clip) else 0.0
    return clip * (level / top) if top > 0 else clip


def _real_cue(i, last_reveal, style):
    """Real recordings from assets/sfx (python -m src.sfx_library); None keeps the synthesized cue."""
    from . import sfx_library
    whoosh = sfx_library.pick("whoosh", i, max_s=.6)
    if whoosh is None:
        return None
    layers = [_peak(whoosh, .45)]
    if last_reveal:
        chime = sfx_library.pick("chime", i, max_s=1.2)
        if chime is not None:
            layers.append(_peak(chime, .22))
    if style in ("flash", "iris", "pixelize", "zoom"):
        hit = sfx_library.pick("impact", i, max_s=.8)
        if hit is not None:
            layers.append(_peak(hit, .32))
    out = np.zeros(max(len(x) for x in layers), np.float32)
    for x in layers:
        out[:len(x)] += x
    return out


def build_mix(voice, music, total, work, transitions=None, real_sfx=True):
    sr = 48000
    size = round(total * sr)
    rng = np.random.default_rng(196911)
    sfx = np.zeros(size, np.float32)
    for i, sentence in enumerate(voice["sentences"]):
        if not i:
            continue
        start = max(0, round((sentence["start"] - .06) * sr))
        style = transitions[i] if transitions and i < len(transitions) else None
        real = _real_cue(i, i == len(voice["sentences"]) - 2, style) if real_sfx else None
        if real is not None:
            end = min(size, start + len(real))
            sfx[start:end] += real[:end-start]
            continue
        length = round(.32 * sr)
        t = np.arange(length) / sr
        noise = rng.normal(0, .15, length)
        # The supplied audio.py's whoosh envelope and reveal-tone approach,
        # retimed to this narration rather than the soldier example's cue table.
        whoosh = noise * np.sin(np.pi * t / .32) ** 2
        if i == len(voice["sentences"]) - 2:
            whoosh += .2 * np.sin(2 * np.pi * 1046 * t) * np.exp(-t * 12)
        style = transitions[i] if transitions and i < len(transitions) else None
        if style in ("flash", "iris", "pixelize", "zoom"):  # low thump marks the bigger reveals
            whoosh += .3 * np.sin(2 * np.pi * 70 * t) * np.exp(-t * 14)
        end = min(size, start + length)
        sfx[start:end] += whoosh[:end-start].astype(np.float32)
    sf.write(work / "cartoon-sfx.wav", sfx, sr, subtype="PCM_24")
    spec = importlib.util.spec_from_file_location("cartoon_level_mix", ASSETS / "cartoon-kit/tools/mix.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    narration = module.read(voice["wav"])
    padded = np.zeros((size, 2), np.float32)
    padded[:min(size, len(narration))] = narration[:size]
    bed = module.read(music["path"])
    if len(bed) < size:
        bed = np.tile(bed, (int(np.ceil(size / len(bed))), 1))
    mixed, levels = module.lock_levels(padded, bed[:size], np.repeat(sfx[:, None], 2, axis=1))
    target = work / "cartoon-mix.wav"
    sf.write(target, mixed, sr, subtype="PCM_24")
    (work / "cartoon-mix.levels.json").write_text(json.dumps(levels, indent=2), encoding="utf-8")
    # Measure first, then apply a single linear gain to the whole mix at export.
    measured = run(["ffmpeg", "-hide_banner", "-i", str(target), "-af",
                    "loudnorm=I=-14:TP=-1.5:print_format=json", "-f", "null", "-"])
    measurement = re.search(r'\{\s*"input_i".*?\}', measured.stderr, re.S)
    loudness = float(json.loads(measurement.group(0))["input_i"]) if measurement else -14
    gain = 10 ** ((-14 - loudness) / 20)
    return target, gain, levels
