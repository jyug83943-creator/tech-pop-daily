"""Offline planner: ideate + content calendar. No network, no API keys.

  python -m src.planner                              # 30 days starting tomorrow, slots from the workflow cron
  python -m src.planner --start 2026-11-03 --days 30

Writes data/plan/calendar_<start>.md, calendar_<start>.json and ideas.md.

Category and format come from the same rotation the engine uses (script_gen.pick_category_and_format),
so the calendar is a preview of the real schedule. A failed or skipped run shifts every later slot.
News topics are unknown until the RSS feeds are read; the calendar only reserves the slot.
"""
import argparse
import datetime as dt
import json
import re
from collections import Counter

from . import ideas, shorts_playbook
from .common import ASSETS, DATA, ROOT, load_config, load_history, log
from .script_gen import cat_info, pick_category_and_format, used_topics

PLAN_DIR = DATA / "plan"
IST = dt.timezone(dt.timedelta(hours=5, minutes=30))

# format -> (hook mechanism, title pattern)
FORMAT_PLAYBOOK = {
    "breaking tech": ("proof first", "[Product]: [what's new]"),
    "three things you didn't know": ("curiosity gap", "3 Things About [Topic]"),
    "numbers that break your brain": ("proof first", "[Number] [Unit]: [Topic]"),
    "should you care": ("problem / agitation", "Should You Care About [Topic]?"),
    "the twist": ("shock / contradiction", "[Topic]: The Twist"),
    "myth versus reality": ("shock / contradiction", "[Topic]: Myth or Fact?"),
    "tiny timeline": ("story open", "[Topic] In 30 Seconds"),
    "hidden reason": ("curiosity gap", "Why [Topic] Works Like That"),
    "then versus now": ("story open", "[Topic]: Then Vs Now"),
    "surprising tech origin": ("curiosity gap", "Where [Topic] Really Came From"),
}

HOOK_TEMPLATES = {
    "shock / contradiction": "[Common belief] is wrong. [One flat, sourced correction].",
    "problem / agitation": "Your [device] keeps [annoyance]. Here is the sourced reason.",
    "story open": "[Date or place]. [One concrete action already underway].",
    "curiosity gap": "[Specific strange result]. The reason arrives in the last line.",
    "proof first": "[Verified number] [unit]. That is [what it measures].",
}

KEYWORDS = {
    "smartphones": "new smartphone launch", "ai tools": "ai tools news", "laptops": "laptop launch",
    "ram, ssds": "pc hardware news", "jobs market": "ai jobs", "5g": "5g network",
    "rumours": "tech rumours", "software": "software update", "tech company news": "tech company news",
    "how a piece": "how tech works", "company and product": "tech history",
    "surprising origins": "tech origin story", "old technology": "old tech still used",
    "early internet": "early internet history", "founders": "tech founder story",
    "celebrities": "celebrity tech facts", "space tech": "space tech",
}

CPM_BY_MONTH = {10: "premium", 11: "premium", 12: "premium", 1: "slump"}


# ───────────────────────────── helpers ─────────────────────────────
def slot_times() -> list[str]:
    """Posting times (IST) read from the workflow cron lines, so the calendar follows the real schedule."""
    wf = ROOT / ".github" / "workflows" / "shorts.yml"
    times = []
    if wf.exists():
        for m in re.finditer(r'cron:\s*"(\d+)\s+(\d+)\s+\*\s+\*\s+\*"', wf.read_text(encoding="utf-8")):
            total = (int(m.group(2)) * 60 + int(m.group(1)) + 330) % 1440
            times.append(f"{total // 60:02d}:{total % 60:02d}")
    return sorted(times) or ["08:37", "13:37", "20:07"]


def keyword_for(name: str) -> str:
    low = name.lower()
    return next((kw for key, kw in KEYWORDS.items() if key in low), " ".join(name.split()[:3]).lower())


def hook_for(fmt_name: str, seed: str) -> dict:
    wanted = FORMAT_PLAYBOOK.get(fmt_name, (None, ""))[0]
    for h in shorts_playbook.HOOK_TYPES:
        if h["name"] == wanted:
            return h
    return shorts_playbook.hook_mechanism(seed)


def black_friday(year: int) -> dt.date:
    first = dt.date(year, 11, 1)
    first_thu = first + dt.timedelta((3 - first.weekday()) % 7)
    return first_thu + dt.timedelta(days=22)


def load_events(start: dt.date, end: dt.date) -> list[dict]:
    """Dated events between start and end+14 days, with a publish-by date."""
    raw = json.loads((ASSETS / "tech_events.json").read_text(encoding="utf-8")).get("events", [])
    horizon = end + dt.timedelta(days=14)
    out = []
    for year in range(start.year, horizon.year + 1):
        bf = black_friday(year)
        cands = [
            {"date": bf, "name": "Black Friday (US)", "kind": "shopping", "topic": "", "lead_days": 5,
             "action": "buyer-guide and price-watch Shorts (information only, affiliate link where relevant)"},
            {"date": bf + dt.timedelta(days=3), "name": "Cyber Monday (US)", "kind": "shopping", "topic": "",
             "lead_days": 5, "action": "last deal round-up before the sales end"},
        ]
        for e in raw:
            if e["day"]:
                cands.append({"date": dt.date(year, e["month"], e["day"]), "name": e["name"], "kind": e["kind"],
                              "topic": e.get("topic", ""), "lead_days": 1,
                              "action": f"evergreen anniversary Short on '{e['topic']}'; re-check the date in the source"})
        out += [c for c in cands if start <= c["date"] <= horizon]
    for c in out:
        c["publish_by"] = c["date"] - dt.timedelta(days=c["lead_days"])
    return sorted(out, key=lambda c: c["date"])


def month_notes(start: dt.date, end: dt.date) -> list[str]:
    raw = json.loads((ASSETS / "tech_events.json").read_text(encoding="utf-8")).get("events", [])
    months = sorted({(start + dt.timedelta(days=i)).month for i in range((end - start).days + 1)})
    return [f"{dt.date(2000, m, 1):%B}: {e['name']}" for m in months for e in raw if e["month"] == m and not e["day"]]


# ───────────────────────────── calendar ─────────────────────────────
def build_calendar(cfg: dict, history: dict, start: dt.date, days: int, per_day: int, skip: int) -> list[dict]:
    times = slot_times()
    times = (times * per_day)[:per_day] if len(times) < per_day else times[:per_day]
    used = set(used_topics(history))
    taken: set[str] = set()
    end = start + dt.timedelta(days=days - 1)
    anniversaries = {e["date"]: e for e in load_events(start, end) if e["kind"] == "anniversary" and e["date"] <= end}
    slots, k = [], 0
    for d in range(days):
        day = start + dt.timedelta(days=d)
        anniv_open = day in anniversaries
        for t in times:
            cat, fmt = pick_category_and_format(cfg, history, offset=skip + k)
            cat = cat_info(cat)
            trending = cat.get("kind") == "news"
            kind = "Trending" if trending else "Evergreen"
            lead = "picked live from the RSS feeds (last %dh), nothing is reserved" % cfg["sources"]["news_max_age_hours"]
            note = ""
            if not trending:
                if anniv_open:
                    ev = anniversaries[day]
                    kind, lead, note, anniv_open = "Hybrid", f"{ev['topic']} (research lead)", ev["name"], False
                else:
                    pick = ideas.leads_for(cat["name"], used | taken, n=1, seed=k, prefer_format=fmt["name"])
                    if pick:
                        taken.add(pick[0]["article"].lower())
                        lead = f"{pick[0]['article']} (research lead: {pick[0]['angle']})"
                    else:
                        lead = "article suggested live by the writer"
            if cat.get("rumour"):
                note = "label as rumour, never as fact"
            elif cat.get("finance"):
                note = "information only, not financial advice"
            hook = hook_for(fmt["name"], f"{day}|{t}|{cat['name']}")
            slots.append({
                "n": k + 1, "date": day.isoformat(), "weekday": f"{day:%a}", "time_ist": t,
                "category": cat["name"], "kind": kind, "format": fmt["name"], "hook": hook["name"],
                "keyword": keyword_for(cat["name"]),
                "title_pattern": FORMAT_PLAYBOOK.get(fmt["name"], ("", "[Topic]"))[1],
                "lead": lead, "note": note,
            })
            k += 1
    return slots


def balance(slots: list[dict]) -> dict:
    total = len(slots)
    c = Counter(s["kind"] for s in slots)
    same_next = [s["n"] for a, s in zip(slots, slots[1:]) if a["category"] == s["category"]]
    return {"total": total, "trending": c["Trending"], "evergreen": c["Evergreen"], "hybrid": c["Hybrid"],
            "trending_pct": round(100 * c["Trending"] / total) if total else 0,
            "same_category_back_to_back": same_next,
            "formats": dict(Counter(s["format"] for s in slots)),
            "categories": dict(Counter(s["category"] for s in slots))}


def render_calendar_md(slots: list[dict], bal: dict, start: dt.date, end: dt.date, cfg: dict, hist_n: int, skip: int) -> str:
    events = load_events(start, end)
    weeks, d = [], start - dt.timedelta(days=start.weekday())
    by_date: dict[str, list[dict]] = {}
    for s in slots:
        by_date.setdefault(s["date"], []).append(s)
    sym = {"Trending": "N", "Evergreen": "E", "Hybrid": "H"}
    while d <= end:
        cells = []
        for i in range(7):
            day = d + dt.timedelta(days=i)
            cells.append(" ".join(sym[s["kind"]] for s in by_date.get(day.isoformat(), [])) or "-")
        weeks.append(f"| {d:%d %b} | " + " | ".join(cells) + " |")
        d += dt.timedelta(days=7)
    cpm = {CPM_BY_MONTH.get(m, "average") for m in {start.month, end.month}}
    lo, hi = shorts_playbook.SHORTS_RPM
    L = [
        f"# Tech Pop Daily content calendar: {start:%d %b %Y} to {end:%d %b %Y}",
        "",
        f"Generated offline by `python -m src.planner` from config.yaml and {hist_n} logged videos. "
        f"Category and format follow the engine's own rotation (offset {skip} runs from now). "
        "A failed or skipped run shifts every later slot, so regenerate after a gap.",
        "",
        "## Month context",
        f"- **Slots**: {bal['total']} Shorts, {len(slots) // max(1, (end - start).days + 1)} per day, IST times "
        f"{', '.join(sorted({s['time_ist'] for s in slots}))} (read from `.github/workflows/shorts.yml`).",
        f"- **CPM window**: {' / '.join(sorted(cpm))}. Q4 (Oct-Dec) is the premium window, January the slump: "
        "prefer monetisable evergreen in Q4 and experiments in January.",
        f"- **Shorts RPM**: ${lo:.2f}-${hi:.2f} per 1,000 engaged views (finance up to "
        f"${shorts_playbook.SHORTS_RPM_FINANCE_MAX:.2f}), so about ${lo * 1000:.0f}-${hi * 1000:.0f} per 1M views. "
        "Background music is synthesised in `src/music.py`, so no licensed-track revenue share applies.",
        "- **Rhythm**: hook inside 3 seconds, a new picture at least every 3 seconds, last line echoes the hook. "
        "Prefer ~15s or 48-60s; 30-45s is the dead zone.",
        "",
        "## Monthly grid",
        "N = news (trending), E = evergreen, H = hybrid (evergreen with an anniversary). One letter per slot, in time order.",
        "",
        "| Week of | Mon | Tue | Wed | Thu | Fri | Sat | Sun |",
        "|---|---|---|---|---|---|---|---|",
        *weeks,
        "",
        "## Schedule",
        "",
        "| # | Date | Day | IST | Type | Category | Format | Hook | Keyword | Topic or lead | Note |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s in slots:
        L.append(f"| {s['n']} | {s['date']} | {s['weekday']} | {s['time_ist']} | {s['kind']} | {s['category']} | "
                 f"{s['format']} | {s['hook']} | {s['keyword']} | {s['lead']} | {s['note']} |")
    L += ["", "## Title pattern by format", "",
          "Title: 20-40 characters, 4-6 words, keyword first, no hashtags. Only ~40 characters show on a phone.", "",
          "| Format | Hook mechanism | Title pattern |", "|---|---|---|"]
    L += [f"| {f} | {h} | {t} |" for f, (h, t) in FORMAT_PLAYBOOK.items()]
    verdict = "PASS" if bal["trending_pct"] <= 30 else "WARNING"
    L += ["", "## Evergreen / trending balance", "",
          f"- Trending {bal['trending']} ({bal['trending_pct']}%), evergreen {bal['evergreen']}, hybrid {bal['hybrid']}.",
          f"- **{verdict}**: the playbook keeps trending content at 30% or less so reach does not collapse when news is thin."]
    if verdict == "WARNING":
        n_news = sum(1 for c in cfg["categories"] if cat_info(c).get("kind") == "news")
        L.append(f"- {n_news} of {len(cfg['categories'])} categories in `config.yaml` are news, so this channel is news-first by design. "
                 "To lower the share, remove a news category or bank evergreen videos with `python -m src.main --queue`.")
    if bal["same_category_back_to_back"]:
        L.append(f"- Same category twice in a row at slots {bal['same_category_back_to_back']} "
                 "(happens where the shuffled cycle restarts).")
    L += ["", "## Key dates and lead times", ""]
    if events:
        L += ["| Date | Event | Publish by | Action |", "|---|---|---|---|"]
        L += [f"| {e['date']:%d %b %Y} | {e['name']} | {e['publish_by']:%d %b %Y} | {e['action']} |" for e in events]
    else:
        L.append("No dated events in this window.")
    notes = month_notes(start, end)
    if notes:
        L += ["", "Seasonal context for these months:", *[f"- {n}" for n in notes]]
    L += ["", "## Production plan", "",
          "- Nothing is filmed: the pipeline writes, voices, visualises and renders each slot automatically.",
          "- Freshness window: Shorts older than ~28-30 days lose distribution, so a gap in posting hurts. "
          "Keep 5-10 evergreen videos banked with `python -m src.main --queue` for days the news feeds are thin.",
          "- Before any week starts: run `python -m src.review` and fix what it flags.",
          "- Long-form bridge: Shorts RPM is tiny. At ~5K subscribers start one 8-minute-plus video a week; "
          "until then the affiliate link and the pinned comment are the only funnel.", ""]
    return "\n".join(L)


# ───────────────────────────── ideate ─────────────────────────────
def render_ideas_md(cfg: dict, history: dict) -> str:
    used = used_topics(history)
    L = [
        "# Idea bank",
        "",
        "Generated offline by `python -m src.planner` from `assets/idea_bank.json`. These are research leads, not facts: "
        "the engine fetches the article and only uses claims it contains. To add more, append to the JSON file.",
        "",
        "| Category | Article | Angle to check | Format | Hook | Status |",
        "|---|---|---|---|---|---|",
    ]
    for i in ideas.load_bank():
        hook = hook_for(i["format"], i["article"])["name"]
        status = "used" if i["article"].lower() in used else "new"
        L.append(f"| {i['category']} | {i['article']} | {i['angle']} | {i['format']} | {hook} | {status} |")
    L += ["", "## Hook templates", "",
          "Fill the brackets only with facts the source article states. Never invent a number or quote.", "",
          "| Mechanism | Template | Device |", "|---|---|---|"]
    L += [f"| {h['name']} | {HOOK_TEMPLATES[h['name']]} | {h['device']} |" for h in shorts_playbook.HOOK_TYPES]
    L += ["", "## Research leads from config.yaml", ""]
    L += [f"- {x}" for x in cfg.get("content_strategy", {}).get("research_leads", [])]
    return "\n".join(L) + "\n"


# ───────────────────────────── CLI ─────────────────────────────
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--start", help="first day, YYYY-MM-DD (default: tomorrow, IST)")
    ap.add_argument("--days", type=int, default=30)
    ap.add_argument("--per-day", type=int, help="slots per day (default: number of cron lines in the workflow)")
    ap.add_argument("--skip", type=int, help="runs between now and the start (default: today's remaining slots)")
    args = ap.parse_args()

    cfg, history = load_config(), load_history()
    now = dt.datetime.now(IST)
    start = dt.date.fromisoformat(args.start) if args.start else now.date() + dt.timedelta(days=1)
    per_day = args.per_day or len(slot_times())
    if args.skip is not None:
        skip = args.skip
    elif start > now.date():
        later = [t for t in slot_times() if t > now.strftime("%H:%M")]
        skip = len(later) + per_day * ((start - now.date()).days - 1)
    else:
        skip = 0
    end = start + dt.timedelta(days=args.days - 1)

    slots = build_calendar(cfg, history, start, args.days, per_day, skip)
    bal = balance(slots)
    PLAN_DIR.mkdir(parents=True, exist_ok=True)
    md = PLAN_DIR / f"calendar_{start.isoformat()}.md"
    md.write_text(render_calendar_md(slots, bal, start, end, cfg, len(history["videos"]), skip), encoding="utf-8")
    (PLAN_DIR / f"calendar_{start.isoformat()}.json").write_text(
        json.dumps({"start": start.isoformat(), "end": end.isoformat(), "balance": bal, "slots": slots},
                   indent=1, ensure_ascii=False), encoding="utf-8")
    (PLAN_DIR / "ideas.md").write_text(render_ideas_md(cfg, history), encoding="utf-8")
    log(f"Calendar: {len(slots)} slots, trending {bal['trending_pct']}% -> {md.relative_to(ROOT)}")
    log(f"Ideas: {len(ideas.load_bank())} leads -> {(PLAN_DIR / 'ideas.md').relative_to(ROOT)}")


if __name__ == "__main__":
    main()
