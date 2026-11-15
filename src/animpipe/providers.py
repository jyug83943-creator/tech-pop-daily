"""Provider adapters. Live = fal.ai (Flux LoRA keyframes, Kling image-to-video) + ElevenLabs (voice, SFX).
DryRun = offline placeholders so the whole pipeline runs and is testable with no keys.

Model ids and voice ids are env-overridable because vendors rename them.
"""
import base64
import os
import subprocess
import time
import wave
from pathlib import Path

import numpy as np
import requests

from ..common import log

SR = 44100


def ffmpeg_exe():
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return "ffmpeg"


def run_ff(*args, cwd=None):
    r = subprocess.run([ffmpeg_exe(), "-y", "-v", "error", *map(str, args)], cwd=cwd,
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"ffmpeg failed: {r.stderr.strip()[-600:]}")


def to_wav(src, dst):
    run_ff("-i", src, "-ac", "1", "-ar", SR, dst)


def write_wav(path, data):
    pcm = (np.clip(data, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def read_wav(path):
    with wave.open(str(path), "rb") as w:
        raw = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768
        return raw, w.getframerate()


def size_for(aspect):
    return (1080, 1920) if aspect == "9:16" else (1920, 1080)


# ───────────── dry run ─────────────
class DryRun:
    name = "dry-run"

    def image(self, prompt, negative, seed, out, size, ref=None, lora=None):
        from PIL import Image, ImageDraw
        w, h = size
        rnd = np.random.default_rng(seed + len(prompt))
        c1, c2 = (tuple(int(x) for x in rnd.integers(40, 220, 3)) for _ in range(2))
        img = Image.new("RGB", (w, h), c1)
        d = ImageDraw.Draw(img)
        d.ellipse([w * .2, h * .3, w * .8, h * .7], fill=c2)
        d.text((40, 40), prompt[:200], fill=(255, 255, 255))
        img.save(out)

    def video(self, image, prompt, seconds, out, size, negative="", camera="static"):
        w, h = size
        z = {"push_in": "min(zoom+0.002,1.4)", "truck_in": "min(zoom+0.002,1.4)",
             "pull_out": "if(eq(on,1),1.4,max(zoom-0.002,1.0))"}.get(camera, "min(zoom+0.0008,1.2)")
        run_ff("-loop", 1, "-i", image, "-t", f"{seconds:.2f}", "-vf",
               f"zoompan=z='{z}':d=1:s={w}x{h}:fps=24,format=yuv420p", "-r", 24, out)

    def voice(self, text, voice_hint, emotions, out):
        words = max(1, len(text.split()))
        dur = max(0.8, words / 2.8)
        t = np.arange(int(SR * dur)) / SR
        write_wav(out, 0.05 * np.sin(2 * np.pi * 180 * t) * (np.sin(2 * np.pi * 3 * t) > 0))

    def sfx(self, prompt, seconds, out):
        t = np.arange(int(SR * seconds)) / SR
        write_wav(out, 0.25 * np.sin(2 * np.pi * 660 * t) * np.exp(-t * 9))


# ───────────── live ─────────────
class Live:
    name = "live (fal.ai + ElevenLabs)"
    IMAGE_MODEL = os.environ.get("ANIM_IMAGE_MODEL", "fal-ai/flux-lora")
    VIDEO_MODEL = os.environ.get("ANIM_VIDEO_MODEL", "fal-ai/kling-video/v2.1/standard/image-to-video")
    VOICE_MODEL = os.environ.get("ANIM_VOICE_MODEL", "eleven_v3")   # v3 understands [excited]-style tags

    def __init__(self, voices=None):
        self.fal = os.environ["FAL_KEY"].strip()
        self.eleven = os.environ["ELEVENLABS_API_KEY"].strip()
        self.voices = voices or {}      # voice_hint -> ElevenLabs voice_id

    def _fal(self, model, payload, timeout=600):
        h = {"Authorization": f"Key {self.fal}"}
        r = requests.post(f"https://queue.fal.run/{model}", json=payload, headers=h, timeout=60)
        r.raise_for_status()
        job = r.json()
        end = time.time() + timeout
        while time.time() < end:
            s = requests.get(job["status_url"], headers=h, timeout=30).json()
            if s.get("status") == "COMPLETED":
                return requests.get(job["response_url"], headers=h, timeout=60).json()
            if s.get("status") in ("FAILED", "ERROR"):
                raise RuntimeError(f"fal job failed: {s}")
            time.sleep(4)
        raise TimeoutError(f"fal job {model} timed out")

    @staticmethod
    def _download(url, out):
        r = requests.get(url, timeout=180)
        r.raise_for_status()
        Path(out).write_bytes(r.content)

    @staticmethod
    def _data_uri(path):
        return "data:image/png;base64," + base64.b64encode(Path(path).read_bytes()).decode()

    def image(self, prompt, negative, seed, out, size, ref=None, lora=None):
        payload = {"prompt": prompt, "seed": seed, "num_images": 1,
                   "image_size": {"width": size[0], "height": size[1]}, "enable_safety_checker": True}
        if lora and lora.get("url"):
            payload["loras"] = [{"path": lora["url"], "scale": lora.get("scale", 0.9)}]
        res = self._fal(self.IMAGE_MODEL, payload)
        self._download(res["images"][0]["url"], out)

    def video(self, image, prompt, seconds, out, size, negative="", camera="static"):
        payload = {"prompt": prompt, "image_url": self._data_uri(image), "duration": "5" if seconds <= 5 else "10",
                   "negative_prompt": negative, "cfg_scale": 0.6}
        res = self._fal(self.VIDEO_MODEL, payload)
        self._download(res["video"]["url"], out)

    def voice(self, text, voice_hint, emotions, out):
        vid = self.voices.get(voice_hint) or os.environ.get("ELEVENLABS_VOICE_ID", "")
        if not vid:
            raise RuntimeError(f"no ElevenLabs voice id for '{voice_hint}'; set ELEVENLABS_VOICE_ID or pass voices")
        tags = "".join(f"[{e}] " for e in emotions or [])
        r = requests.post(f"https://api.elevenlabs.io/v1/text-to-speech/{vid}",
                          headers={"xi-api-key": self.eleven}, timeout=120,
                          json={"text": tags + text, "model_id": self.VOICE_MODEL})
        r.raise_for_status()
        tmp = Path(out).with_suffix(".mp3")
        tmp.write_bytes(r.content)
        to_wav(tmp, out)

    def sfx(self, prompt, seconds, out):
        r = requests.post("https://api.elevenlabs.io/v1/sound-generation",
                          headers={"xi-api-key": self.eleven}, timeout=120,
                          json={"text": prompt, "duration_seconds": min(max(seconds, 0.5), 22)})
        r.raise_for_status()
        tmp = Path(out).with_suffix(".mp3")
        tmp.write_bytes(r.content)
        to_wav(tmp, out)


def pick(dry_run=False, voices=None):
    have = os.environ.get("FAL_KEY") and os.environ.get("ELEVENLABS_API_KEY")
    if dry_run or not have:
        if not dry_run:
            log("FAL_KEY / ELEVENLABS_API_KEY missing: running in dry-run mode")
        return DryRun()
    return Live(voices)
