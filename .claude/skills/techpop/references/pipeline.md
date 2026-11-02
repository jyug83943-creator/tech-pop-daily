# Pipeline

`python -m src.main` makes one Short end to end. Each stage is one module in `src/`.

| Stage | Module | What it does | Needs network |
|---|---|---|---|
| 1. Script | `script_gen.py`, `news.py`, `ideas.py` | Rotates category and format. News: reads RSS, opens the article. Evergreen: Gemini suggests Wikipedia titles (with idea-bank leads), the article text is downloaded. Gemini writes only from that text and quotes evidence for every claim; code checks each quote exists in the source. `quality_score` rates retention signals. | Yes (offline: fallback fact) |
| 2. Voice | `tts.py` | Kokoro neural voice from `models/` with word timings. Edge voices are an alternative engine. | No for Kokoro |
| 3. Visuals | `visuals.py` | One picture or clip per sentence: Pexels video, Pexels photo, Unsplash, Wikimedia Commons, Wikipedia images, then an animated gradient with an emoji. | Yes (offline: gradient only) |
| 4. Music | `music.py` | Synthesised background track (numpy). No licensed audio, so no revenue share. | No |
| 5. Captions | `captions.py` | ASS word-by-word captions, label, knowledge cards. | No |
| 6. Render | `render.py` | ffmpeg: scenes, grade, logo end card, ducked music, loudness. `extract_cover` saves a still. | No |
| 7. Upload | `upload.py`, `reelqueue.py` | YouTube Data API and Instagram Graph API; `--queue` banks evergreen videos for later Reels. | Yes |

Support modules: `common.py` (paths, config, history, ffmpeg), `shorts_playbook.py` (Shorts numbers and the pre-upload check), `planner.py` and `review.py` (offline tools), `download_models.py`.

## Run modes

| Flag | Effect |
|---|---|
| `--no-upload` | Render only. Still writes `data/history.json`. |
| `--offline [--fact-id ID]` | Fallback bank, offline visuals, no internet. |
| `--queue` | Evergreen topics only, saved in `queue/`, no upload. |
| `--keep-work` | Keep the `out/work_*` folder. |

## Data files

- `data/history.json`: every video made (topic, title, origin, quality score, shorts check, ids). Drives the rotation and duplicate checks.
- `out/<stamp>_<slug>.mp4|.json|.jpg`: video, `{meta, script}`, cover still.
- `data/plan/`: calendar, ideas and audit written by the offline tools.
- `assets/`: `fallback_tech.json` (hand-checked facts), `idea_bank.json`, `tech_events.json`, fonts, brand mark.

## Schedule

`.github/workflows/shorts.yml` runs three crons a day (UTC 03:07, 08:07, 14:37 = IST 08:37, 13:37, 20:07). `planner.slot_times()` reads them, so the calendar follows any change.
