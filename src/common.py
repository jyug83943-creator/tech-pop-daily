"""Shared helpers: paths, config, history, logging, ffmpeg runner."""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
FONTS = ASSETS / "fonts"
MODELS = ROOT / "models"
DATA = ROOT / "data"
OUT = ROOT / "out"
QUEUE = ROOT / "queue"
HISTORY_FILE = DATA / "history.json"

# Load .env if present
_env_path = ROOT / ".env"
if _env_path.exists():
    for _line in _env_path.read_text(encoding="utf-8").splitlines():
        _line = _line.strip()
        if _line and not _line.startswith("#") and "=" in _line:
            _k, _v = _line.split("=", 1)
            os.environ.setdefault(_k.strip(), _v.strip())



def log(msg: str) -> None:
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def load_config() -> dict:
    with open(ROOT / "config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def load_history() -> dict:
    if HISTORY_FILE.exists():
        with open(HISTORY_FILE, encoding="utf-8") as f:
            h = json.load(f)
    else:
        h = {}
    h.setdefault("videos", [])
    h.setdefault("recent_clip_ids", [])
    h.setdefault("recent_creatives", [])
    return h


def published(h: dict) -> list:
    """Every posted video record: the daily Shorts (videos) plus serial story parts (serials)."""
    return list(h.get("videos", [])) + list(h.get("serials", []))


def save_history(h: dict) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    h["videos"] = h["videos"][-3000:]
    h["recent_clip_ids"] = h["recent_clip_ids"][-600:]
    h["recent_creatives"] = h["recent_creatives"][-24:]
    tmp = HISTORY_FILE.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(h, f, indent=1, ensure_ascii=False)
    tmp.replace(HISTORY_FILE)


def user_agent(cfg: dict) -> str:
    return f"MindPopShortsBot/1.0 ({cfg['channel'].get('contact_email', 'no-contact')})"


def slugify(text: str, maxlen: int = 40) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return s[:maxlen].strip("-") or "short"


def run(cmd, cwd=None, quiet=True):
    """Run a command; raise with the tail of stderr if it fails."""
    if cmd and cmd[0] == "ffmpeg":
        from imageio_ffmpeg import get_ffmpeg_exe
        cmd = [get_ffmpeg_exe(), *cmd[1:]]
    p = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode != 0:
        sys.stderr.write(p.stderr[-4000:])
        raise RuntimeError(f"Command failed ({p.returncode}): {' '.join(map(str, cmd[:6]))} ...")
    if not quiet:
        print(p.stdout)
    return p


def ffprobe_duration(path) -> float:
    try:
        from imageio_ffmpeg import read_frames
        frames = read_frames(str(path), pix_fmt="rgb24")
        meta = next(frames)
        frames.close()
        return float(meta.get("duration") or 0.0)
    except Exception:  # noqa: BLE001
        return 0.0


def find_emoji_font():
    candidates = [
        ASSETS / "fonts" / "NotoColorEmoji.ttf",
        Path("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"),
        Path("/usr/share/fonts/noto/NotoColorEmoji.ttf"),
        Path("/usr/share/fonts/google-noto-emoji/NotoColorEmoji.ttf"),
    ]
    for c in candidates:
        if c.exists():
            return c
    return None
