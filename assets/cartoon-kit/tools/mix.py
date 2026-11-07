"""Level-locked mix missing from the supplied kit. No voice retiming or ducking.

python assets/cartoon-kit/tools/mix.py voice.wav music.wav sfx.wav output.wav
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np
import soundfile as sf
from scipy.signal import resample_poly


def read(path, sr=48000):
    audio, original_sr = sf.read(path, dtype="float32", always_2d=True)
    if original_sr != sr:
        divisor = math.gcd(original_sr, sr)
        audio = resample_poly(audio, sr // divisor, original_sr // divisor, axis=0)
    if audio.shape[1] == 1:
        audio = np.repeat(audio, 2, axis=1)
    return audio[:, :2]


def lock_levels(voice, music, sfx):
    n = len(voice)
    def fit(audio):
        result = np.zeros_like(voice)
        result[:min(n, len(audio))] = audio[:n]
        return result
    music, sfx = fit(music), fit(sfx)
    mono = np.sqrt(np.mean(voice ** 2, axis=1))
    gate = np.abs(mono) > max(1e-5, float(np.max(np.abs(mono))) * .08)
    if not np.any(gate):
        raise ValueError("Cannot level-lock a silent voiceover")
    rms = lambda audio: float(np.sqrt(np.mean(audio[gate] ** 2)))
    voice_rms = rms(voice)
    music *= .5 * voice_rms / max(rms(music), 1e-10)
    sfx *= .5 * voice_rms / max(rms(sfx), 1e-10)
    cap = .7 * float(np.max(np.abs(voice)))
    sfx *= min(1, cap / max(float(np.max(np.abs(sfx))), 1e-10))
    mixed = voice + music + sfx
    gain = min(1, .84 / max(float(np.max(np.abs(mixed))), 1e-10))
    return mixed * gain, {"music_to_voice_db": 20 * math.log10(max(rms(music) / voice_rms, 1e-10)),
                          "sfx_to_voice_db": 20 * math.log10(max(rms(sfx) / voice_rms, 1e-10)),
                          "sfx_peak_to_voice_peak": float(np.max(np.abs(sfx))) / max(float(np.max(np.abs(voice))), 1e-10),
                          "common_gain": gain, "voice_retimed": False, "ducking": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("voice", "music", "sfx", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    mixed, levels = lock_levels(read(args.voice), read(args.music), read(args.sfx))
    sf.write(args.output, mixed, 48000, subtype="PCM_24")
    args.output.with_suffix(".levels.json").write_text(json.dumps(levels, indent=2), encoding="utf-8")
    print(json.dumps(levels))


if __name__ == "__main__":
    main()
