"""Offline audit of the channel setup and everything the engine has produced. No network, no API keys.

  python -m src.review

Reads config.yaml, data/history.json, out/*.json, queue/*.json and the fallback bank, scores each script
with shorts_playbook, and writes data/plan/audit.md. It cannot see views or retention: that needs YouTube
Analytics (OAuth with the Analytics scope), which the upload token does not have.
"""
import json
import os
import statistics
from collections import Counter

from . import shorts_playbook as pb
from .common import OUT, QUEUE, ROOT, ffprobe_duration, load_config, load_history, log
from .planner import PLAN_DIR


def _scripts() -> list[tuple[str, dict, float]]:
    """(file name, script, seconds) for every rendered Short in out/ and queue/. Seconds is 0 if unreadable."""
    found = []
    for folder in (OUT, QUEUE):
        for js in sorted(folder.glob("*.json")) if folder.exists() else []:
            try:
                data = json.loads(js.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if not isinstance(data, dict):
                continue
            script = data.get("script")
            mp4 = js.with_suffix(".mp4")
            secs = ffprobe_duration(mp4) if mp4.exists() else 0.0
            if script and script.get("sentences"):
                found.append((js.name, script, secs))
    return found


def _wc(script: dict) -> int:
    return sum(len(s.get("text", "").split()) for s in script["sentences"])


def audit() -> tuple[list[tuple[str, str, str]], list[str]]:
    """Return (findings as (severity, what, fix), facts for the summary section)."""
    cfg, hist = load_config(), load_history()
    F: list[tuple[str, str, str]] = []
    facts: list[str] = []

    # ── config ──
    aff = cfg.get("affiliate", {})
    tag = (os.environ.get("AMAZON_IN_TAG") or aff.get("amazon_in_tag") or "")
    if aff.get("enabled") and (not tag or tag.startswith("YOUR-")):
        F.append(("HIGH", "Affiliate is enabled but config.yaml still has the placeholder tag (no AMAZON_IN_TAG in this shell), "
                  "so no link is added unless the GitHub secret AMAZON_IN_TAG is set.",
                  "Set affiliate.amazon_in_tag in config.yaml, or confirm the AMAZON_IN_TAG repo secret exists."))
    if not cfg["upload"].get("contains_synthetic_media"):
        F.append(("HIGH", "AI-voice disclosure is off.", "Set upload.contains_synthetic_media: true."))
    if len(cfg["upload"].get("extra_hashtags", [])) > pb.HASHTAGS_MAX:
        F.append(("LOW", "More default hashtags than the 5 YouTube honours.", "Trim upload.extra_hashtags to 5."))
    news = sum(1 for c in cfg["categories"] if isinstance(c, dict) and c.get("kind") == "news")
    facts.append(f"{news} of {len(cfg['categories'])} categories are news, {len(cfg['formats'])} formats, "
                 f"{len(cfg['sources']['rss'])} RSS feeds.")

    # ── rendered Shorts ──
    items = _scripts()
    secs = [s for _, _, s in items if s > 0]
    wps = [_wc(sc) / s for _, sc, s in items if s > 0]
    if secs:
        facts.append(f"Measured {len(secs)} rendered Shorts: {min(secs):.0f}-{max(secs):.0f}s, "
                     f"{statistics.mean(wps):.1f} spoken words per second.")
        rate = statistics.mean(wps)
        lo_w, hi_w = cfg["video"]["min_words"], cfg["video"]["max_words"]
        facts.append(f"video.min_words/max_words {lo_w}-{hi_w} gives about {lo_w / rate:.0f}-{hi_w / rate:.0f}s "
                     f"(estimate from the measured rate); words 30s = {30 * rate:.0f}, 45s = {45 * rate:.0f}.")
        if hi_w / rate > 30:
            F.append(("MEDIUM", f"Scripts above ~{30 * rate:.0f} words land in the playbook's 30-45s dead zone "
                      f"(the config allows up to {hi_w}).",
                      f"Test ~{48 * rate:.0f}-{58 * rate:.0f} words for 48-60s Shorts or ~{15 * rate:.0f} words for ~15s ones, "
                      "then compare viewed-vs-swiped in YouTube Studio."))
    for name, sc, s in items:
        chk = pb.predict(sc, [], s)
        for r, fx in zip(chk["risks"], chk["fixes"]):
            F.append(("MEDIUM", f"{name}: {r}.", fx.capitalize() + "."))
    dup = [t for t, n in Counter(sc.get("topic", "") for _, sc, _ in items).items() if n > 1]
    if dup:
        F.append(("LOW", f"Duplicate rendered topics in out/ or queue/: {dup}.", "Delete the older copies before uploading."))
    work = [p for p in OUT.glob("work_*")] if OUT.exists() else []
    if work:
        F.append(("LOW", f"{len(work)} leftover work_ folders in out/.", "Safe to delete; they only hold intermediate files."))

    # ── fallback bank ──
    bank_path = ROOT / cfg.get("fallback", {}).get("file", "assets/fallback_tech.json")
    if bank_path.exists():
        for b in json.loads(bank_path.read_text(encoding="utf-8")):
            if not pb.title_ok(b.get("title", "")):
                F.append(("MEDIUM", f"Fallback fact '{b['id']}' title is {len(b['title'])} characters.",
                          f"Shorten to {pb.TITLE_MIN}-{pb.TITLE_MAX}."))
            if not pb.hook_ok(b["sentences"][0]["text"]):
                F.append(("MEDIUM", f"Fallback fact '{b['id']}' hook is {len(b['sentences'][0]['text'].split())} words.",
                          f"Cut to {pb.HOOK_WORDS[0]}-{pb.HOOK_WORDS[1]} words."))

    # ── history ──
    vids = hist["videos"]
    if vids:
        days = sorted({v["date"][:10] for v in vids})
        facts.append(f"{len(vids)} logged videos over {len(days)} day(s), {days[0]} to {days[-1]}; target is 3 per day.")
        facts.append("Origin mix: " + ", ".join(f"{k} {n}" for k, n in Counter(v.get("origin", "?") for v in vids).items()) + ".")
        unposted = sum(1 for v in vids if not v.get("video_id"))
        if unposted:
            F.append(("MEDIUM", f"{unposted} of {len(vids)} logged videos have no YouTube video id (not uploaded or failed).",
                      "Check upload_error in data/history.json, or confirm they were made with --no-upload."))
        scores = [v["quality_score"] for v in vids if isinstance(v.get("quality_score"), (int, float))]
        if scores:
            facts.append(f"Quality score: mean {statistics.mean(scores):.0f}, lowest {min(scores)} (of {len(scores)} scored).")
        low = [v["topic"] for v in vids if isinstance(v.get("quality_score"), (int, float)) and v["quality_score"] < 70]
        if low:
            F.append(("MEDIUM", f"Low quality score (<70): {low[:5]}.", "Read the 'misses' in the log and tune the writer prompt."))
        checks = Counter(v.get("shorts_check", "not logged") for v in vids)
        facts.append("Shorts check: " + ", ".join(f"{k} {n}" for k, n in checks.items()) + ".")
        old_tag = sum(1 for v in vids if "#shorts" in v.get("title", "").lower())
        if old_tag:
            facts.append(f"{old_tag} older titles still end in #shorts; new uploads no longer do.")
    else:
        F.append(("LOW", "No videos logged yet.", "Run python -m src.main --no-upload once."))
    return F, facts


def render(F, facts) -> str:
    order = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    L = ["# Offline audit", "",
         "Generated by `python -m src.review`. Static checks only: views, retention and CTR need YouTube Analytics.", "",
         "## Facts", *[f"- {f}" for f in facts], "", "## Findings", ""]
    if not F:
        L.append("Nothing to fix.")
    else:
        L += ["| Severity | Finding | Fix |", "|---|---|---|"]
        L += [f"| {s} | {w} | {x} |" for s, w, x in sorted(F, key=lambda f: order[f[0]])]
    return "\n".join(L) + "\n"


def main():
    F, facts = audit()
    PLAN_DIR.mkdir(parents=True, exist_ok=True)
    path = PLAN_DIR / "audit.md"
    path.write_text(render(F, facts), encoding="utf-8")
    for f in facts:
        log(f)
    for s, w, x in sorted(F, key=lambda f: {"HIGH": 0, "MEDIUM": 1, "LOW": 2}[f[0]]):
        log(f"[{s}] {w} -> {x}")
    log(f"Audit written to {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
