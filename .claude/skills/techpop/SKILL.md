---
name: techpop
description: >
  Operate the Tech Pop Daily Shorts + Reels engine in this repo, offline-first.
  Make a Short, preview or regenerate the 30-day content calendar, extend the idea
  bank, audit the channel setup and generated videos, and check or write upload
  metadata. Runs only local code: no YouTube API, no keys, no internet needed
  for planning and audits.
  Triggers on: "techpop", "tech pop", "make a short", "render a short", "content calendar",
  "30 day plan", "idea bank", "offline audit", "check my shorts", "shorts check",
  "fallback fact", "queue reels", "title and hashtags for this short".
tools:
  - Read
  - Write
  - Edit
  - Bash
  - Grep
  - Glob
---

# Tech Pop Daily: project skill

Router for this repo's own tools. It follows the layout of the `youtube` skill
(`sub-skills/`, `references/`, `templates/`) but every command runs code in `src/`.
Use `/youtube` for channel strategy that needs live YouTube data; use this skill
for anything the repo can answer offline.

## Context (do not ask the user again)

- Channel: Tech Pop Daily, @TechPopDaily, AI-voiced tech news, launches, rumours and tech history, 3 vertical Shorts a day (IST 08:37, 13:37, 20:07) plus Instagram Reels.
- Size tier: new, under 1K subscribers. Goal: growth first, then YouTube Partner Program.
- Hard limits: source-backed facts only, no invented quotes or numbers, no financial advice, AI-voice disclosure stays on.
- Python 3.10+, ffmpeg via `imageio-ffmpeg`. Models live in `models/` (`python -m src.download_models`).

## Command router

| Intent | Sub-skill | Command it runs |
|---|---|---|
| Make or test one Short | `sub-skills/make.md` | `python -m src.main --offline --fact-id first-sms --no-upload` |
| 30-day calendar | `sub-skills/plan.md` | `python -m src.planner` |
| New topic ideas, hooks | `sub-skills/ideate.md` | `python -m src.planner`, then edit `assets/idea_bank.json` |
| Audit setup and output | `sub-skills/review.md` | `python -m src.review` |
| Title, description, hashtags, pinned comment | `sub-skills/metadata.md` | reads `src/upload.py`, `src/shorts_playbook.py` |
| Long film drawn in code + Shorts cut from it | `sub-skills/cinema.md` | `python -m src.cinema <slug> --beats` → `--stills` → render → `--upload` |
| Long 16:9 sketch videos: tech news, IPL, money, systems, life stories | `sub-skills/sketch.md` | `python -m src.sketch_plan` → story JSON → `python -m src.film <story> --stills` → render → owner OK → `--upload` |
| Serial cliffhanger story seasons (Part 1, 2, 3...) | `sub-skills/serial.md` | `python -m src.serial --write` → `<season> --part 1 --stills` → `--next --upload` |

If the request is about views, retention, CTR, competitors or Studio settings, say it needs live data and route to `/youtube analyze`, `/youtube audit` or `/youtube competitor`.

## Quality gates (every route)

1. Offline first: never call a network API for planning, ideas, audits or checks.
2. Facts: ideas are research leads. A claim is only publishable if the fetched source article contains it.
3. Numbers come from `src/shorts_playbook.py`, which is the single source of truth. Change the number there, not in docs.
4. After a code change run `python -m src.review` and `python -c "import src.main"`.
5. Never commit `client_secret.json`, `.env` or tokens. Never upload without the user asking.

## References

- `references/pipeline.md`: stages, files, data flow, run modes
- `references/shorts-rules.md`: hook, title, length, hashtag, loop numbers and where code enforces them
- `references/content-rules.md`: safety and monetisation rules the engine follows
- `references/sources-and-visuals.md`: RSS feeds, Wikipedia, image sources and credits

## Templates

- `templates/formats.md`: the 10 video formats with their hook mechanism and title pattern
- `templates/short-brief.md`: one-page brief for a single Short
