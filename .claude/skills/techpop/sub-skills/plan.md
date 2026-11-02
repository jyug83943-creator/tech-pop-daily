# 30-day content calendar

Preview the schedule the engine will follow. Fully offline.

## Run

```
python -m src.planner                              # tomorrow, 30 days, slots from the workflow cron
python -m src.planner --start 2026-11-03 --days 30
python -m src.planner --per-day 2 --skip 0          # override slots per day or rotation offset
```

Output goes to `data/plan/calendar_<start>.md` and `.json`.

## What the calendar contains

- Monthly grid with N (news), E (evergreen), H (evergreen on an anniversary) per slot.
- One row per slot: date, IST time, category, format, hook mechanism, target keyword, topic or lead.
- Title pattern by format, balance check, key dates with publish-by dates, CPM and seasonal notes.

## How slots are chosen

Category and format come from `script_gen.pick_category_and_format`, the same function the engine calls, offset by the number of runs between now and the start date. News slots only reserve the slot: the topic is read from the RSS feeds at run time. Evergreen slots get an unused lead from `assets/idea_bank.json`, preferring one written for that slot's format. Anniversary dates come from `assets/tech_events.json`.

## After running

1. Report the trending share. The playbook caps trending at 30%; this channel is news-first, so say so plainly instead of hiding the WARNING.
2. Regenerate after any gap in posting, a config change, or a new idea-bank entry.
3. If the calendar looks too news-heavy, offer `--queue` banking or removing a news category. Do not change `config.yaml` unasked.
