"""Prepare a measurement sheet and compare Shorts at the same age.

python -m src.performance
Fill metrics.csv with YouTube Studio measurements, then rerun. Blank metrics
remain unknown; they are never treated as zero or as proof of a winning topic.
"""
import csv
import statistics
import math
from collections import defaultdict

from . import learn
from .common import DATA, load_history, log, published

FIELDS = ["video_id", "title", "topic", "snapshot_hours", "engaged_views",
          "stayed_to_watch_percent", "average_percentage_viewed", "subscribers_gained",
          "experiment", "variant", "test_variable", "duration_seconds", "hook_seconds",
          "likes", "comments", "shares", "retention_drop_second", "notes",
          "average_view_seconds", "measured_by"]


def next_edit_actions(row):
    """User's experiment targets; observations never guarantee future performance."""
    def number(key):
        try:
            value = float(row.get(key) or "")
            return value if math.isfinite(value) and value >= 0 else None
        except (ValueError, TypeError):
            return None
    actions = []
    stayed, viewed, drop = (number(k) for k in ("stayed_to_watch_percent", "average_percentage_viewed", "retention_drop_second"))
    # Targets from the owner's Shorts brief (2026-11-30): stayed to watch 75%+, average viewed 85%+.
    if stayed is not None and stayed < 50:
        actions.append("Under 50% stayed to watch: the idea itself did not pull. Pick a stronger topic or angle; "
                       "also test a different first-frame visual and a shorter opening promise.")
    elif stayed is not None and stayed < 75:
        actions.append("Test one hook change (and the first-frame visual) against the 75% stayed-to-watch target.")
    if viewed is not None and viewed < 85:
        actions.append("Average viewed is under 85%: the story sags. Review the context section for exposition; "
                       "shorten the next script without cutting the reveal.")
    if drop is not None:
        actions.append(f"Inspect the observed drop at {drop:g}s before deciding whether to remove 4-5 seconds of setup.")
    if stayed is None or viewed is None:
        actions.append("Retention measurements are incomplete; do not call this a winner yet.")
    return actions


def summarize(rows):
    groups = defaultdict(list)
    for row in rows:
        try:
            views = float(row.get("engaged_views") or "")
            subs = float(row.get("subscribers_gained") or "")
            age = float(row.get("snapshot_hours") or "")
        except ValueError:
            continue
        if not all(math.isfinite(n) for n in (views, age, subs)) or views <= 0 or age <= 0 or subs < 0:
            continue
        groups[age].append((row, views, subs * 1000 / views))
    lines = ["# Measured Shorts performance", "",
             "Compare snapshots at the same age. These are observations, not predictions.", ""]
    if not groups:
        lines += ["No complete measurements yet. Fill metrics.csv from YouTube Studio.",
                  "Use engaged views, not the larger raw Shorts start/replay count.",
                  "For each video, record separate snapshots at 48 and 168 hours."]
    for age, entries in sorted(groups.items()):
        lines += [f"## {age:g}-hour snapshots", "",
                  f"{len(entries)} videos; median engaged views: {statistics.median(v for _, v, _ in entries):.0f}.",
                  f"Median subscribers per 1,000 engaged views: {statistics.median(s for _, _, s in entries):.2f}.", "",
                  "| Video | Engaged views | Subscribers / 1,000 engaged views |",
                  "|---|---:|---:|"]
        for row, views, rate in sorted(entries, key=lambda item: item[2], reverse=True):
            title = row.get("title", "").replace("|", "/")
            lines.append(f"| {title} | {views:g} | {rate:.2f} |")
        lines.append("")
        median = statistics.median(v for _, v, _ in entries)
        def metric(row, name):
            try:
                value = float(row.get(name) or "")
            except (TypeError, ValueError):
                return "unknown"
            return f"{value:g}" if math.isfinite(value) and value >= 0 else "unknown"
        lines += ["| Video | Stayed to watch % | Average viewed % | Views / cohort median | Variant |",
                  "|---|---:|---:|---:|---|"]
        for row, views, _ in entries:
            lines.append(f"| {row.get('title', '').replace('|', '/')} | {metric(row, 'stayed_to_watch_percent')} | "
                         f"{metric(row, 'average_percentage_viewed')} | {views / median:.2f}× | "
                         f"{row.get('variant', '').replace('|', '/')} |")
        lines += ["", "For an experiment, change one variable (hook, pacing, title or visual treatment).",
                  "Compare variants at the same age; a high ratio is an observation, not proof of causation.",
                  "Record the first sharp retention drop and review that moment in the next edit.", ""]
        lines += ["Experiment targets: stayed to watch 70%+, average viewed 90-110%; these are targets, not forecasts.", ""]
        for row, views, rate in entries:
            for action in next_edit_actions(row):
                lines.append(f"- {row.get('title', 'Untitled')}: {action}")
        if 3 <= len(entries) <= 5:
            lines.append("Review this 3-5 video batch before changing the next batch's main story angle.")
        median_subs = statistics.median(rate for _, _, rate in entries)
        followups = [row.get("topic") or row.get("title") for row, views, rate in entries
                     if views >= median * 2 and rate > median_subs]
        for topic in followups:
            lines.append(f"- Follow-up research candidate: {topic}. Investigate two distinct related hardware stories this week; verify both before production.")
    return "\n".join(lines) + "\n"


def learning_section(history):
    """Which hook mechanisms and formats the engine now favours, from measured views per day."""
    lines = ["", "## Learning weights (views per day vs. channel median)", ""]
    found = False
    for key in ("hook_type", "format", "title_style", "viewer_outcome"):
        weights = learn.weights(history, key)
        if weights:
            found = True
            lines.append(f"- {key}: " + ", ".join(f"{k} {w:.2f}x" for k, w in sorted(weights.items(), key=lambda i: -i[1])))
    if not found:
        lines.append(f"Not enough data yet: need {learn.MIN_SAMPLES}+ videos per option, each at least "
                     f"{learn.MIN_AGE_HOURS}h old with fetched stats. Selection stays on the normal rotation.")
    lines.append("Views are observed reach, not proof of cause; the engine keeps exploring every option.")
    return "\n".join(lines) + "\n"


def main():
    folder = DATA / "performance"
    folder.mkdir(parents=True, exist_ok=True)
    sheet = folder / "metrics.csv"
    rows = []
    if sheet.exists():
        with sheet.open(encoding="utf-8-sig", newline="") as source:
            rows = list(csv.DictReader(source))
    known = {(row["video_id"], row["snapshot_hours"]) for row in rows}
    for video in published(load_history()):
        if not video.get("video_id"):
            continue
        for age in ("48", "72", "168"):
            key = (video["video_id"], age)
            if key not in known:
                rows.append({"video_id": key[0], "snapshot_hours": age,
                             "title": video.get("title", ""), "topic": video.get("topic", "")})
                known.add(key)
    from . import analytics
    if analytics.credentials_present():
        log(f"Analytics: filled {analytics.fill_rows(rows, load_history())} snapshot rows")
    else:
        log("Analytics token not set; fill metrics from YouTube Studio or run get_refresh_token.py --analytics")
    with sheet.open("w", encoding="utf-8-sig", newline="") as target:
        extra = sorted({key for row in rows for key in row if key not in FIELDS})
        writer = csv.DictWriter(target, fieldnames=FIELDS + extra)
        writer.writeheader()
        writer.writerows(rows)
    history = load_history()
    if learn.refresh_stats(history):
        from .common import save_history
        save_history(history)
    report = folder / "summary.md"
    report.write_text(summarize(rows) + learning_section(history), encoding="utf-8")
    log(f"Measurement sheet: {sheet}")
    log(f"Performance report: {report}")


if __name__ == "__main__":
    main()
