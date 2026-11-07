"""Prepare a measurement sheet and compare Shorts at the same age.

python -m src.performance
Fill metrics.csv with YouTube Studio measurements, then rerun. Blank metrics
remain unknown; they are never treated as zero or as proof of a winning topic.
"""
import csv
import statistics
import math
from collections import defaultdict

from .common import DATA, load_history, log

FIELDS = ["video_id", "title", "topic", "snapshot_hours", "engaged_views",
          "stayed_to_watch_percent", "average_percentage_viewed", "subscribers_gained",
          "experiment", "variant", "test_variable", "duration_seconds", "hook_seconds",
          "likes", "comments", "shares", "retention_drop_second", "notes"]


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
    for video in load_history()["videos"]:
        if not video.get("video_id"):
            continue
        for age in ("48", "168"):
            key = (video["video_id"], age)
            if key not in known:
                rows.append({"video_id": key[0], "snapshot_hours": age,
                             "title": video.get("title", ""), "topic": video.get("topic", "")})
                known.add(key)
    with sheet.open("w", encoding="utf-8-sig", newline="") as target:
        extra = sorted({key for row in rows for key in row if key not in FIELDS})
        writer = csv.DictWriter(target, fieldnames=FIELDS + extra)
        writer.writeheader()
        writer.writerows(rows)
    report = folder / "summary.md"
    report.write_text(summarize(rows), encoding="utf-8")
    log(f"Measurement sheet: {sheet}")
    log(f"Performance report: {report}")


if __name__ == "__main__":
    main()
