"""Optional post-render pass: apply effects from the `effects` skill (.claude/skills/effects) to a finished Short.

Config (`effects` block in the project config):
    enabled: true            # off by default
    pool: [moody]            # full-frame colour grade, rotates pop/warm/cool per Short
    max_effects: 1

Never raises: on any failure the original video is kept.
"""
import json
import subprocess
import sys

from .common import ROOT, log

FX = ROOT / ".claude" / "skills" / "effects" / "scripts" / "fx.py"
DEFAULT_POOL = ["moody"]
GRADES = ["pop", "warm", "cool"]  # tested on the Short layout; text/zoom effects clash with title chip + captions


def _keyword(script):
    words = [w for w in (script.get("label") or script.get("topic") or "TECH").upper().split() if len(w) > 2]
    return (words[0] if words else "TECH")[:12]


def _hook_lines(script):
    sents = script.get("sentences") or []
    words = (sents[0].get("text", "") if sents else script.get("topic", "")).split()
    mid = max(1, len(words) // 2)
    return " ".join(words[:mid]), " ".join(words[mid:]) or " "


def build_plan(script, seconds, cfg, seed=0):
    ec = cfg.get("effects", {})
    pool = ec.get("pool") or DEFAULT_POOL
    n = max(1, int(ec.get("max_effects", 2)))
    chosen = [pool[(seed + i) % len(pool)] for i in range(min(n, len(pool)))]
    plan, t = [], 0.4
    for fx in chosen:
        d = {"fx": fx, "start": round(t, 2), "end": round(min(t + 2.2, seconds - 0.2), 2)}
        if fx == "backdrop-word":
            d["text"] = _keyword(script)
        elif fx == "headline-box":
            d["text"] = "|".join(_hook_lines(script))
        elif fx == "moody":
            d["start"], d["end"] = 0.0, round(seconds, 2)
            d["grade"] = GRADES[seed % len(GRADES)]
        if d["end"] - d["start"] > 0.5:
            plan.append(d)
        t += 3.0
    return plan


def apply(video_path, script, seconds, cfg, work, seed=0):
    """Return video_path; on success the file is replaced by the effects version."""
    if not cfg.get("effects", {}).get("enabled", False):
        return video_path
    if not FX.exists():
        log("effects skill missing - skipping effects")
        return video_path
    plan = build_plan(script, seconds, cfg, seed)
    if not plan:
        return video_path
    plan_file = work / "effects_plan.json"
    plan_file.write_text(json.dumps({"effects": plan}), encoding="utf-8")
    tmp = video_path.with_name(video_path.stem + "_fx.mp4")
    try:
        p = subprocess.run([sys.executable, str(FX), "--plan", str(plan_file), str(video_path), str(tmp)],
                           capture_output=True, text=True, timeout=900)
        if p.returncode != 0 or not tmp.exists() or tmp.stat().st_size < 10_000:
            raise RuntimeError((p.stderr or p.stdout)[-400:])
        tmp.replace(video_path)
        log("Effects applied: " + ", ".join(d["fx"] for d in plan))
    except Exception as e:  # noqa: BLE001
        log(f"Effects failed, keeping plain video: {e}")
        tmp.unlink(missing_ok=True)
    return video_path
