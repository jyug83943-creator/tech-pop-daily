"""Sketch video planner: which niche and topic the next 16:9 sketch video covers.

Every niche in assets/sketch_niches.json gets TRY_EACH posted videos first. After that the next niche is a
weighted pick by measured views (learn.weights over the posted sketch films), so niches that earn views get more
slots and no niche is ever starved. Topics are leads to research, never facts.

python -m src.sketch_plan            # the next 4 niches and topics
python -m src.sketch_plan -n 8 --refresh   # fetch public view counts for posted sketch films first
"""
import argparse
import time

from . import learn
from .common import ASSETS, load_history, save_history

NICHES_FILE = ASSETS / "sketch_niches.json"
TRY_EACH = 2  # posted videos per niche before views steer the mix


def load_niches() -> dict:
    import json
    return json.loads(NICHES_FILE.read_text(encoding="utf-8"))["niches"]


def _posted(history: dict, niches: dict) -> list:
    """Uploaded sketch films (a film record with a known niche and a YouTube ID)."""
    return [r for r in history.get("films", []) if r.get("niche") in niches and r.get("film_id")]


def _as_videos(records: list) -> list:
    """Film records in the shape learn.weights reads (its dates carry a time)."""
    return [{"niche": r["niche"], "stats": r.get("stats"),
             "date": r.get("date", "") + (" 00:00" if len(r.get("date", "")) == 10 else "")} for r in records]


def next_niche(history: dict, niches: dict | None = None, seed: int = 0, now: float | None = None) -> str:
    niches = niches or load_niches()
    order, posted = list(niches), _posted(history, niches)
    counts = {n: sum(r["niche"] == n for r in posted) for n in order}
    fewest = min(counts.values())
    if fewest < TRY_EACH:
        return next(n for n in order if counts[n] == fewest)
    weights = learn.weights({"videos": _as_videos(posted)}, "niche", now)
    return learn.pick(order, lambda n: n, weights, seed)


def plan(history: dict, n: int = 4, niches: dict | None = None) -> list[dict]:
    """The next `n` videos as {niche, label, title, angle, rules}; each pick counts as posted for the next one."""
    niches = niches or load_niches()
    sim = {"films": list(history.get("films", []))}
    used = {r.get("topic") for r in sim["films"]}
    rows = []
    for i in range(n):
        key = next_niche(sim, niches, seed=len(sim["films"]))
        topic = next((t for t in niches[key]["topics"] if t["title"] not in used), niches[key]["topics"][i % len(niches[key]["topics"])])
        used.add(topic["title"])
        sim["films"].append({"niche": key, "film_id": f"planned-{i}", "topic": topic["title"]})
        rows.append({"niche": key, "label": niches[key]["label"], "title": topic["title"], "angle": topic["angle"],
                     "rules": niches[key]["rules"]})
    return rows


def refresh(history: dict, client=None, now: float | None = None) -> int:
    """Fetch public view counts for posted sketch films (learn.refresh_stats on a view of them)."""
    niches = load_niches()
    view = [{"video_id": r["film_id"], "stats": r.get("stats"), "_rec": r} for r in _posted(history, niches)]
    updated = learn.refresh_stats({"videos": view}, client, now if now is not None else time.time())
    for v in view:
        if v.get("stats"):
            v["_rec"]["stats"] = v["stats"]
    return updated


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-n", type=int, default=4, help="how many videos to plan")
    parser.add_argument("--refresh", action="store_true", help="fetch public view counts first (needs YouTube access)")
    args = parser.parse_args()
    history = load_history()
    if args.refresh:
        print(f"Updated view counts for {refresh(history)} sketch films")
        save_history(history)
    for i, row in enumerate(plan(history, args.n), 1):
        print(f"{i}. [{row['label']}] {row['title']}\n   {row['angle']}\n   Rules: {row['rules']}")


if __name__ == "__main__":
    main()
