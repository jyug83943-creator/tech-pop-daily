"""A small library of real sound effects for the renders and for the real-sfx skill.

Two tiers, each a folder with a real-sfx `catalog.json` (type, file, source, hit, hits_in_source):
  assets/sfx/openverse/  real recordings, CC0 / Public Domain Mark only, found through Openverse (mostly Freesound).
                         No attribution is legally needed; CREDITS.md lists every source anyway.
  assets/sfx/earshot/    fallback takes rendered by earshot (github.com/Leonxlnx/earshot, MIT) from its catalogue
                         of designs learned from public-domain recordings. Used only where Openverse found nothing.

    python -m src.sfx_library                 # fetch / render every kind that is missing
    python -m src.sfx_library --kinds whoosh,pop --per-kind 6
    python -m src.sfx_library --register      # also add both folders to .claude/skills/real-sfx/config.json

Renders pick from here with `pick(kind, seed)`; an empty library means the old synthesized sounds stay.
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
import requests
import soundfile as sf

from .common import ASSETS, ROOT, log, user_agent

SFX_DIR = ASSETS / "sfx"
SR = 48000

# real-sfx pack type -> (Openverse queries, earshot words, longest seconds kept)
KINDS = {
    "whoosh": (["whoosh", "swoosh", "swish"], "a fast whoosh", 2.0),
    "impact": (["cinematic impact", "boom hit", "thud"], "a deep cinematic impact", 3.0),
    "riser": (["riser", "uplifter"], "a short tension riser", 4.0),
    "pop": (["pop", "bubble pop"], "a soft pop", 1.0),
    "chime": (["chime", "ding"], "a bright notification chime", 2.5),
    "click": (["mouse click", "button click"], "a mouse click", 0.6),
    "typing": (["keyboard typing", "typewriter"], "keyboard typing", 4.0),
    "camera": (["camera shutter"], "a camera shutter", 1.2),
    "paper": (["paper rustle", "page turn"], "a page turn", 2.0),
    "glitch": (["glitch", "digital glitch"], "a short digital glitch", 1.5),
}
# earshot is not a recording: never fill these from it (the main library or silence is better).
EARSHOT_SKIP: set = set()


def _rel(path):
    return str(Path(path).relative_to(ROOT)).replace("\\", "/")


def _slug(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "sound").lower()).strip("-")[:40] or "sound"


def _catalog(tier):
    path = SFX_DIR / tier / "catalog.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def _save_catalog(tier, rows):
    folder = SFX_DIR / tier
    folder.mkdir(parents=True, exist_ok=True)
    rows = sorted(rows, key=lambda r: (r["type"], r["file"]))
    (folder / "catalog.json").write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = [f"# {tier} sound effects", ""]
    for r in rows:
        lines.append(f"- `{r['file']}` ({r['type']}): {r['source']} - {r.get('creator') or 'unknown'}, "
                     f"{r['license']} {r.get('url', '')}".rstrip())
    (folder / "CREDITS.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _to_flac(src, dst, max_s):
    """Leading silence off, at most max_s seconds, a short fade where it was cut, mono 48 kHz FLAC."""
    filters = (f"silenceremove=start_periods=1:start_threshold=-50dB,atrim=0:{max_s},"
               f"afade=t=out:st={max(0.0, max_s - 0.12):.2f}:d=0.12")
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(src), "-af", filters,
                    "-ac", "1", "-ar", str(SR), str(dst)], check=True)
    audio, _ = sf.read(dst, dtype="float32")
    if len(audio) < SR * 0.05 or float(np.abs(audio).max()) < 0.01:
        dst.unlink(missing_ok=True)
        raise RuntimeError("silent or empty")


def fetch_openverse(kind, cfg, per_kind=4):
    """CC0 / PDM recordings of one kind; returns new catalog rows."""
    from . import openverse
    queries, _, max_s = KINDS[kind]
    rows = _catalog("openverse")
    have = {r["id"] for r in rows}
    count = sum(r["type"] == kind for r in rows)
    added = []
    folder = SFX_DIR / "openverse" / kind
    folder.mkdir(parents=True, exist_ok=True)
    for q in queries:
        if count >= per_kind:
            break
        try:
            results = openverse.search("audio", q, cfg, license="cc0,pdm", length="shortest", page_size=20,
                                     excluded_source="wikimedia_audio")  # Lingua Libre words, not SFX
        except Exception as e:  # noqa: BLE001
            log(f"  Openverse audio search failed for '{q}': {e}")
            continue
        # Short single sounds first; a 60 s "pack" of whooshes is not one whoosh.
        for item in sorted(results, key=lambda x: x.get("duration") or 10**9):
            if count >= per_kind:
                break
            dur = (item.get("duration") or 0) / 1000
            if item["id"] in have or not openverse.reusable(item, public_domain_only=True) or not item.get("url"):
                continue
            if not 0.08 <= dur <= max_s * 3:
                continue
            target = folder / f"{_slug(item.get('title'))}_{item['id'][:8]}.flac"
            try:
                with tempfile.TemporaryDirectory() as tmp:
                    raw = Path(tmp) / ("raw." + (item.get("filetype") or "mp3"))
                    r = requests.get(item["url"], timeout=60, headers={"User-Agent": user_agent(cfg)})
                    r.raise_for_status()
                    if len(r.content) > 20 * 1024 * 1024:
                        continue
                    raw.write_bytes(r.content)
                    _to_flac(raw, target, max_s)
            except Exception as e:  # noqa: BLE001
                log(f"  skip {item.get('title')!r}: {e}")
                continue
            row = {"file": _rel(target)[len("assets/sfx/openverse/"):], "type": kind, "hit": 0, "hits_in_source": 1,
                   "id": item["id"], "source": item.get("title") or "", "creator": item.get("creator") or "",
                   "license": openverse.license_name(item), "url": item.get("foreign_landing_url", ""),
                   "provider": item.get("source") or ""}
            rows.append(row)
            added.append(row)
            have.add(item["id"])
            count += 1
            log(f"  + {kind}: {row['source'][:50]} ({row['license']}, {dur:.1f}s)")
    _save_catalog("openverse", rows)
    return added


def render_earshot(kind, takes=3):
    """Fallback takes from earshot; returns new catalog rows (empty when earshot is not installed)."""
    if kind in EARSHOT_SKIP:
        return []
    _, words, max_s = KINDS[kind]
    rows = _catalog("earshot")
    if any(r["type"] == kind for r in rows):
        return []
    folder = SFX_DIR / "earshot" / kind
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / f"{kind}.wav"
        phrase = {1: words, 2: f"two variations of {words}", 3: f"three variations of {words}"}.get(takes, words)
        try:
            p = subprocess.run([sys.executable, "-m", "earshot", "make", phrase, "-o", str(out)],
                               capture_output=True, text=True, timeout=300)
        except Exception as e:  # noqa: BLE001
            log(f"  earshot unavailable: {e}")
            return []
        if p.returncode or "makes no" in p.stdout:
            log(f"  earshot has no {kind}: {(p.stderr or p.stdout).strip().splitlines()[-1:]}")
            return []
        design = re.search(r":\s*([\w/-]+)\s*\(", p.stdout)
        added = []
        for wav in sorted(Path(tmp).glob(f"{kind}*.wav")):
            target = folder / f"earshot_{wav.stem}.flac"
            try:
                _to_flac(wav, target, max_s)
            except Exception:  # noqa: BLE001
                continue
            added.append({"file": _rel(target)[len("assets/sfx/earshot/"):], "type": kind, "hit": 0,
                          "hits_in_source": 1, "id": f"earshot:{kind}:{wav.stem}",
                          "source": f"earshot design {design.group(1) if design else words}",
                          "creator": "earshot (MIT)", "license": "MIT / own render", "url": ""})
    _save_catalog("earshot", rows + added)
    for r in added:
        log(f"  + {kind}: {r['source']} ({r['file']})")
    return added


def build(cfg, kinds=None, per_kind=4, earshot=True):
    for kind in kinds or KINDS:
        log(f"SFX {kind}")
        fetch_openverse(kind, cfg, per_kind)
        if earshot:
            render_earshot(kind)


def register():
    """Add both tiers to the real-sfx skill config and rebuild its index."""
    setup = ROOT / ".claude/skills/real-sfx/scripts/setup.py"
    if not setup.exists():
        log("real-sfx skill not installed (.claude/skills/real-sfx)")
        return
    for name, tier in (("openverse", "main"), ("earshot", "extra")):
        if (SFX_DIR / name / "catalog.json").exists():
            subprocess.run([sys.executable, str(setup), "add-library", name, str(SFX_DIR / name), "--tier", tier],
                           cwd=setup.parent.parent, check=True)
    subprocess.run([sys.executable, "scripts/build_index.py"], cwd=setup.parent.parent, check=True)


_cache = {}


def pick(kind, seed=0, max_s=None):
    """A mono float32 48 kHz clip of this kind (real recordings first, earshot takes second), or None."""
    for tier in ("openverse", "earshot"):
        rows = [r for r in _catalog(tier) if r["type"] == kind and (SFX_DIR / tier / r["file"]).exists()]
        if not rows:
            continue
        row = rows[seed % len(rows)]
        path = SFX_DIR / tier / row["file"]
        if path not in _cache:
            audio, sr = sf.read(path, dtype="float32", always_2d=True)
            audio = audio.mean(axis=1)
            if sr != SR:
                audio = np.interp(np.arange(round(len(audio) * SR / sr)) * sr / SR,
                                  np.arange(len(audio)), audio).astype(np.float32)
            _cache[path] = audio
        clip = _cache[path]
        return clip[:round(max_s * SR)] if max_s else clip
    return None


def main():
    from .common import load_config
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--kinds", default="", help="comma list of " + ", ".join(KINDS))
    ap.add_argument("--per-kind", type=int, default=4)
    ap.add_argument("--no-earshot", action="store_true")
    ap.add_argument("--register", action="store_true", help="add the folders to the real-sfx skill config")
    a = ap.parse_args()
    kinds = [k.strip() for k in a.kinds.split(",") if k.strip()] or None
    unknown = set(kinds or []) - set(KINDS)
    if unknown:
        sys.exit(f"unknown kinds: {', '.join(sorted(unknown))}")
    build(load_config(), kinds, a.per_kind, earshot=not a.no_earshot)
    if a.register:
        register()


if __name__ == "__main__":
    main()
