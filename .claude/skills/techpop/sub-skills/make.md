# Make a Short

Render one Short locally. No upload unless the user asks.

## Inputs

- Mode: `offline` (hand-checked fallback fact, no internet), `online` (RSS or Wikipedia plus Gemini, needs `GEMINI_API_KEY`), or `queue` (evergreen banked into `queue/`).
- For offline: a fact id from `assets/fallback_tech.json`: `first-sms`, `first-mouse`, `first-website`, `apollo-computer`, `google-backrub`, `first-iphone`.

## Steps

1. Pick the command:
   - Offline: `python -m src.main --offline --fact-id <id> --no-upload`
   - Online, no upload: `python -m src.main --no-upload`
   - Bank evergreen for later Reels: `python -m src.main --queue`
2. Read the log. Confirm the `Shorts check` line is `PASS`, and read any `tip:` lines under it.
3. Open the MP4 and the `.jpg` cover in `out/` (or `queue/`). Check the first second: label, first caption and a picture, no blank frame.
4. Read `out/<name>.json`: `meta.title`, `meta.description`, `meta.pinned_comment`, `meta.cover`, and `script.sentences`.
5. Report the check result, the length and what to fix. Do not upload.

## Side effects to mention

`main.py` appends an entry to `data/history.json` even with `--no-upload`, which shifts the category rotation by one. Tell the user before running tests that would pollute the history, or copy the file first.

## Quality criteria

- Hook 5-12 words and spoken inside 3 seconds.
- Title 20-40 characters, no `#shorts` in it.
- No scene over about 5 seconds with one picture.
- Closing line echoes the hook or asks one easy question.
