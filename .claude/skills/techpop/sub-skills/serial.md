# Serial stories (multi-part cliffhanger Shorts)

Code: `src/serial.py`. Spec: `docs/superpowers/specs/2026-11-29-serial-stories-design.md`.

A season is 3-5 parts (default 4) of one original story, posted one part per day in the 18:37 IST slot
(`.github/workflows/film.yml`, 13:07 UTC). Genres alternate: `tech_mystery`, then `drama`. Each part is a
60-100 s vertical Short drawn by the Tech Pop Tales cartoon engine with the drama grade (letterbox bars,
season tint, grain), a `PART n OF N` title chip, a frozen cliffhanger frame with a sting, and a
`TO BE CONTINUED` / `THE END` card.

## Commands

| Goal | Command |
|---|---|
| Write a new season (Gemini) | `python -m src.serial --write [--genre tech_mystery\|drama] [--idea "..."] [--parts 4]` |
| See seasons and what is posted | `python -m src.serial --list` |
| Review one part (contact sheet) | `python -m src.serial <season> --part 2 --stills` |
| Render one part in full | `python -m src.serial <season> --part 2 [--look flat]` |
| Preview the next part without posting | `python -m src.serial --next` |
| Post the next part (what the workflow runs) | `python -m src.serial --next --upload` |

## What the writer must deliver (checked in code)

- Bible first: a central secret (revealed in the last or second-to-last part), at least 2 twists, each
  with its setup in an EARLIER part, characters who each hide something, one arc that changes.
- Part 2+ opens with a narrator recap starting "Last time" (at most 14 words) and answers the last cliffhanger.
- Every part but the finale ends on a line that leaves a question open (`shorts_playbook.ending_is_cliffhanger`).
- 3-4 scenes, 12-20 beats; the season cast is forced onto every part.
- A head-writer pass scores hook, secret, twist, cliffhanger, characters, stakes; under 8 gets one rewrite.
- Invented people, companies, places only; 13+ safe (no gore, sexual content, self-harm, slurs).

## Files and state

- `data/serials/<slug>/season.json`: bible, genre, tint, idea, and per part `video_id`, `published_at`,
  `pending_upload`. `part-<n>.json` is a normal `film.py` story with serial fields
  (`series`, `end_label`, `cta`, `freeze`, `grade`, `tint`, `serial`).
- Posted parts are also recorded under `serials` in `data/history.json` (same shape as daily Shorts plus
  `kind: serial`), so playlists (`src/playlists.py`) and measurement (`src/performance.py`, `src/analytics.py`)
  pick them up through `common.published`.
- A part left `pending_upload` stops the next run: find the video in Studio, put its ID in `season.json`
  as `video_id`, remove `pending_upload`, and the next run continues with the following part.
- To edit a line before it posts, edit `part-<n>.json` and re-render with `--part n --stills`.

## Review checklist before a season goes live

1. Read `season.json` -> `bible`: does the secret land, are the twists fair, is each cliffhanger answered?
2. Read every part's lines in order: recap, cliffhanger, no real names.
3. `--part 1 --stills`: bars, tint, captions readable, end card fits.
4. Watch one full render: spoken length 60-100 s, freeze + sting, end card voice line.
