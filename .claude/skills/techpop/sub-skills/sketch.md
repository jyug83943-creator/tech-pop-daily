# Sketch videos: long 16:9 hand-drawn explainers

Design: `docs/superpowers/specs/2026-12-08-wide-sketch-news-design.md`. Owner asked 2026-12-08 for proper long
videos in full-screen 16:9 with animated sketches, in Hinglish, across niches (tech news, IPL, money, systems,
life stories), keeping whatever earns views.

## Commands

| Step | Command |
|---|---|
| Pick the next niches and topics | `python -m src.sketch_plan -n 4` (add `--refresh` to fetch view counts first) |
| Check a story | `python -m src.film <story> --stills` → `out/work_film_<story>/film-look.jpg` |
| Render the video | `python -m src.film <story>` → `out/film_<story>.mp4` (1920x1080) + `.json` |
| Render in the cloud | GitHub Actions → "Render a 16:9 sketch video" (`.github/workflows/sketch.yml`), render only |
| Upload (only after the owner has watched it and said yes) | `python -m src.film <story> --upload` |
| Tests | `python -m unittest discover -s tests -p "test_film_sketch.py"` and `-p "test_sketch_plan.py"` |

Force the offline voice with `FILM_HINDI_VOICE=kokoro`. If Edge fails on any line, the whole film is re-recorded
with Kokoro `hm_omega`, so one film never mixes two voices.

## Story file (`assets/explainers/<name>.json`)

Copy `assets/explainers/ipl-2027-auction-preview.json`. Required: `"format": "explainer"`, `"look": "sketch"`,
`"lang": "hi"`, `"host"` (a cast id standing in slot `left`), `sources` (title + url), and `niche` + `topic` from
`sketch_plan` so the planner learns from the views. Optional: `tags`, `hashtags`.

Each scene: `label`, `stage` (host on `left`), one `board`, beats (narrator only, 3-40 words). Optional `tag`
(`SPECULATION`, `ESTIMATE`, `DEBATED`, `THOUGHT EXPERIMENT`). Beats may carry `show` (board items visible by the
end of this beat, counting up), `stat` ({value up to 10 characters, label}), `verdict` (TRUE ... FALSE), `emotion`, `emote`.

| board `type` | items | item fields |
|---|---|---|
| `flow` | 2-5 | `label` |
| `compare` | 2 | `label`, `points` (up to 3) |
| `timeline` | 2-6 | `when`, `label` |
| `table` | 1-8 rows | `cells` matching 2-4 `columns`; needs `as_of` |
| `bars` | 2-10 | `label`, `value` (number); needs `as_of`; optional `unit` |
| `lineup` | 11-12 | `label`, `role` (12th = impact player) |

Board titles up to 50 characters; every label, date, point and cell up to 28.

## Writing recipe

- 7-10 scenes, 850-1000 Hinglish words, 6-8 minutes. Hindi in Devanagari, English names in Latin.
- Open with the biggest verified number and a question. Every scene opens on a real question (`?`) so no stretch
  runs past 90 s without one; the film log prints `retention tip` lines when one does.
- One money or life lesson line per video, framed as a general idea, never as advice.
- End with the answer (`moral`) and a comment question (`question`).

## Source rules (all niches)

- Every number on screen and in narration comes from a listed source, read on the date in `as_of` / `review`.
- Official first: iplt20.com / BCCI for IPL, RBI and ministries for money and systems, company releases for tech.
  A number seen only on a fan or aggregator site is not used (for IPL 2027 the aggregators got MI's purse wrong).
- Predictions, targets and playing XIs carry `SPECULATION`.
- Statements are reported in indirect speech with the outlet named. Controversies give the record and the other
  side. No rumours, no private life, no invented quotes.
- No IPL or team logos, official photos or match footage; players appear as names only.
- No betting, odds, fantasy tips, buy or sell advice, or promised returns. AI disclosure stays on.
