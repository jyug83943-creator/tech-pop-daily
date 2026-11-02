# Offline review

Static audit of the setup and everything already rendered. It is the offline stand-in for `/youtube audit` and `/youtube analyze`: it cannot see views, retention or CTR.

## Run

```
python -m src.review
```

Writes `data/plan/audit.md` and prints findings sorted HIGH, MEDIUM, LOW.

## What it checks

- Config: affiliate tag still a placeholder, AI-voice disclosure on, hashtag count, news share.
- Rendered Shorts in `out/` and `queue/`: title length, hook words, duplicate topics, leftover `work_` folders. Measures real length and words per second from the MP4s.
- Word range against the 30-45s dead zone.
- Fallback bank titles and hooks.
- `data/history.json`: upload coverage, quality scores, Shorts check mix, origin mix, old `#shorts` titles.

## After running

1. Fix HIGH items first, with the user's agreement when they touch `config.yaml` or secrets.
2. For each MEDIUM item either fix it or say why it stays.
3. Never delete files from `out/` without asking; list them and let the user decide.
4. For real performance questions, tell the user to export Studio analytics or set up the Analytics OAuth scope, then use `/youtube analyze`.
