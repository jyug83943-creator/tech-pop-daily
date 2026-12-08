# Tech Pop Daily – project notes for Claude

Automated tech-news and tech-history YouTube Shorts + Instagram Reels engine (see README.md).
Pipeline: `src/main.py` → script_gen → tts → visuals → music → captions → render → upload.

## YouTube skill (`/youtube`)

The `claude-youtube` skill (AgriciDaniel/claude-youtube) is installed in `.claude/skills/youtube/`.
Full upstream clone: `vendor/claude-youtube/` (gitignored; `git pull` there to update, then re-copy
`vendor/claude-youtube/skills/claude-youtube/*` into `.claude/skills/youtube/`).

Channel context for the skill's context-gathering step (do not ask the user again):
- Niche: AI-voiced tech news, gadget launches, rumours and tech-history facts, vertical Shorts only, up to 4 per week (cadence gate, below)
- Format type: Shorts-first channel (`templates/shorts-first-channel.md`)
- Size tier: New (< 1K subscribers) – confirm in YouTube Studio before tier-specific advice
- Goal: Growth first, then YouTube Partner Program monetisation. Owner targets (2026-11-26), double the standard YPP bar:
  - 10,000 subscribers (headline goal)
  - Monetisation bar x2 (owner's own figures doubled): 2,000 subscribers AND (16,000 public watch hours in the last 365 days OR 40 million public Shorts views in the last 90 days)
  - YouTube's official bar for new creators from 2027-02-01 is 8,000 qualified watch hours/365 d OR 20M qualified Shorts views/90 d (YouTube blog, 2026-08-10; subscriber rule not stated there, confirm in Studio). The owner's doubled numbers are an internal stretch target on top of that.
  - Baseline 2026-11-26: 14 subs, about 10k views per 28 days (about 120 per Short). Per-video goal: 10-20k views, judged by the median of 10-Short batches.
  - Long-form: owner approved faceless videos, 1 per week first, then 2-3 per week. Presenter videos stay off.
  - Plans: `data/plan/growth_plan.md`, `data/plan/content_playbook.md`.
- Handle: @TechPopDaily
- Hard limits: source-backed facts only, no invented quotes, no financial advice, AI-voice disclosure stays on

Useful commands here: `/youtube hook`, `/youtube shorts`, `/youtube ideate`, `/youtube seo`,
`/youtube analyze`, `/youtube calendar`, `/youtube audit`.
Execution scripts (`.claude/skills/youtube/execution/`) need `YOUTUBE_API_KEY` or
`~/.claude/youtube-credentials.json`; analytics needs OAuth with the Analytics scope, which the
upload refresh token does not have.

## Where the skill's rules are applied in code

`src/shorts_playbook.py` holds the numbers from the Shorts playbook, retention guide and SEO playbook:
- `script_gen.py`: hook mechanism (5 types from the hook sub-skill) and Shorts rules go into the writer prompt; title length feeds `quality_score`
- `upload.py`: title without `#shorts`, at most 3 hashtags within 60 characters (broad `#shorts`, one niche topic tag, the series tag from `extra_hashtags`), `pinned_comment` saved in the output JSON
- Titles: the writer also returns `title_variants` (curiosity gap / high stakes / contrarian). `shorts_playbook.choose_title` keeps the main title when it passes length + grounding (no number the narration doesn't say). Other valid titles go to `title_alternatives` in the output JSON for manual A/B tests. `title_style` is recorded in history
- Tags: `keyword_tiers` (long_tail / niche / head / branded; head from `upload.head_tags`) and `tag_list` (500-character YouTube budget, quotes counted) replace the flat tag list; the cluster is saved as `keyword_cluster`
- Viewer outcome: every Short and presenter video (short and `--long`) is framed around ONE of six viewer outcomes (`shorts_playbook.VIEWER_OUTCOMES`: make money, save money, save time, reduce effort, earn status, mitigate risk). The hook and title promise that outcome, plus one "why this matters to you" line; each outcome has a guard so it never adds facts, promises or advice. Stable pick per topic, tilted by `learn.weights(history, "viewer_outcome")`; recorded in history. Presenter long videos also open OLD WAY vs NEW WAY and end each chapter on the viewer's gain
- Multipart: every part except the last must end on an open question (`ending_is_cliffhanger`). `episodes.build_series` retries once, then falls back to the standalone. `predict` gives a tip, never a block, so a published series can't stall
- Title learning: `choose_title` makes a stable weighted pick among the valid titles. The main title has weight 2, each variant 1, both multiplied by `learn.weights(history, "title_style")` (`cfg["_title_weights"]`). Variants must win sometimes, or no style data builds up
- Measurement: `src/analytics.py` fills blank `metrics.csv` snapshot rows from the YouTube Analytics API. It uses its own read-only token (`get_refresh_token.py --analytics`, secrets `YT_ANALYTICS_*`) and waits until a window's days are final. Hand-typed Studio values are kept; refused or missing metrics stay blank. "Stayed to watch" is Studio-only. `.github/workflows/performance.yml` runs `src.performance` daily
- Long-form: `cinema.retention_notes` (part cliffhangers + `open_loop_gaps`, a new question or "but" turn at least every 90 s) is appended to `beats.md`; `film.open_loop_notes` is logged and saved as `retention_notes` in the film JSON
- `main.py`: logs a pre-upload `Shorts check` (hook length, hook seconds, long scenes, title length, plus advice `tip:` lines for the 30-45s dead zone, loop echo and keyword in the description lead) and stores it in `data/history.json`; saves a cover still next to each video (`render.extract_cover`)

## Posting cadence (`src/cadence.py`)

Owner's Shorts brief (2026-11-30): quality over volume, give each Short time to be tested. `cadence.decide` lets a
Short post only when the last Short (daily `videos` + `serials`, by `publish_at` > `published_at` > `date`) is at
least `cadence.min_gap_hours` (24) old, 48 h (`winner_hold_hours`) when it already has `winner_multiple` (2x) the
median views of the previous 10, and at most `max_per_week` (4) in any 7 days, spread 168/4 = 42 h apart.
`shorts.yml` runs it as a cheap `gate` job before installing anything; `src.daily` and `src.serial --next --upload`
re-check after refreshing view counts. Manual runs bypass it (`ignore_cadence` input / `FORCE_POST=true`).
`script_gen.hook_pass` writes the hook last: `content_strategy.hook_candidates` (10) hooks for the finished script,
keeps the first that passes length, number grounding, subject, loop echo, `validate_script` and scores as well.
Retention targets in `performance.next_edit_actions`: stayed to watch 75%+ (under 50% = weak idea), viewed 85%+.
Tests: `tests/test_cadence.py`.

Daily cap (`src/pacing.py`, all upload kinds): `upload.upload_video` schedules any upload that would put a UTC day
over `upload.max_public_per_day` (4) public posts (Shorts, serial parts, films, film teasers, cinema films and their
Shorts, deep dives) to the next day with room, at the caller's own time or `upload.defer_time_utc`. Callers record
`meta["publish_at"]` after the upload so later runs count it on its release day. Cadence skips a Short before it
renders; pacing defers whatever still uploads. Pacing errors never block an upload. Tests: `tests/test_pacing.py`.

## Deep dives (`src/deepdive.py`)

`python -m src.deepdive` lists winning Shorts (measured views, no deep dive yet). `--video-id ID` (or `--topic "<Wikipedia title>" --short-id ID`) has Gemini write a 3-5 minute narrator-only explainer from the Short's own Wikipedia article: 6-10 scenes, 450-780 words, every number must appear in the article (retries feed problems back, 3 tries). Story lands in `assets/explainers/deepdive-<topic>.json` (outside `--next`/`--all`). `--render` renders it with the explainer look; `--upload` posts it, links the Short in the description, records `deepdives` in history and writes `out/deepdive_<name>.md` (the API cannot set "Related video", so that Studio step is manual). Tests: `tests/test_deepdive.py`.

## Hindi / Hinglish edition (`--lang hi`)

`python -m src.main --lang hi [--voice-gender female] [--no-upload]` makes the same Short in Hinglish: `src/hindi.py` has Gemini
rewrite the script (Devanagari, English tech names kept in Latin; `hindi.check` rejects changed sentence count, lost or added
numbers, or non-Devanagari lines, 3 tries). Voice is Edge `hi-IN-MadhurNeural` / `SwaraNeural` (falls back to Kokoro `hm_omega`),
captions use bundled Noto Sans Devanagari with Poppins for Latin runs (`captions._mixed_fonts`), upload language is `hi`.
The Hindi edition never advances the English series (`episodes.mark_published` is skipped). Tests: `tests/test_hindi.py`.

## Openverse, real SFX, earshot

- `src/openverse.py`: client for the Openverse API (WordPress/openverse). Keyless; `OPENVERSE_CLIENT_ID` +
  `OPENVERSE_CLIENT_SECRET` raise the rate limit. Anonymous `page_size` max is 20 (above that: 401).
- `visuals.openverse_photo` (provider `openverse` in `visuals.order`): CC0 / PDM / CC BY / CC BY-SA only (no NC, no ND,
  no mature), Wikimedia excluded (the `commons` provider covers it). Tags are loose, so the title must carry a query word.
  Flickr throttles bursts with 403; the Openverse `/thumb/?full_size=true` proxy is the fallback.
- `python -m src.sfx_library [--kinds whoosh,pop] [--register]`: `assets/sfx/openverse/` holds CC0 / PDM recordings
  found through Openverse (Freesound), `assets/sfx/earshot/` holds fallback takes rendered by earshot. Both carry a
  real-sfx `catalog.json` and `CREDITS.md`. `--register` adds them to `.claude/skills/real-sfx/config.json` (main /
  extra tier) and rebuilds the skill's index.
- `cartoon_audio.build_mix` uses real whoosh / chime / impact from that library (`sfx_library.pick`) and falls back to
  the synthesized cues when it is empty; `cartoon.real_sfx: false` forces the synth.
- Skills: `/real-sfx` (Clipwing, sound-design a finished MP4 from the library), `/real-sound` and `/earshot`
  (Leonxlnx/earshot). Upstream clones: `vendor/clipwing-skills/`, `vendor/earshot/` (gitignored). earshot is installed
  with `pip install -e vendor/earshot` (base only; the 2 GB listening models come with `earshot[listen]`). Run it as
  `python -m earshot`, the `earshot.exe` script dir is not on PATH.

## Sketch videos (16:9, `--look sketch`)

Owner asked 2026-12-08 for proper long videos in full-screen 16:9 with animated sketches, in Hinglish, across
niches: tech news, IPL (auction, targets, XIs, stats, uncapped players' stories, statements, controversies), money,
systems, life stories, keeping what earns views. `python -m src.film <story>` on an `assets/explainers/` story with
`"look": "sketch"` renders 1920x1080: paper, a host (`host`, slot `left`) who acts the narration, one animated board
per scene (`flow`, `compare`, `timeline`, `table`, `bars`, `lineup`; `film/boards.js`), stat and verdict cards,
Hinglish captions. `"lang": "hi"` narrates with Edge `hi-IN-MadhurNeural` (whole film falls back to Kokoro
`hm_omega`). `python -m src.sketch_plan` picks the next niches and topics (`assets/sketch_niches.json`): every niche
twice first, then weighted by measured views; uploads record `niche` and `topic`. `.github/workflows/sketch.yml`
renders on demand and never uploads. First video: `ipl-2027-auction-preview` (auction 16 Dec 2026). Guide:
`.claude/skills/techpop/sub-skills/sketch.md`. Tests: `tests/test_film_sketch.py`, `tests/test_sketch_plan.py`.

## Cinema films (`src/cinema.py`)

Long-form films drawn entirely in code (canvas engine in `assets/cinema/engine/`), one continuous camera
move over a desk of real public-domain prints. Each part is re-rendered as a vertical Short. Stories live
in `assets/cinema/<slug>/story.json`. Rules and workflow: `.claude/skills/techpop/sub-skills/cinema.md`.
`.github/workflows/cinema.yml` posts the next unposted story on Saturdays (film live, Shorts scheduled
one per day). Posted films are recorded under `cinema` in `data/history.json`.

## Serial stories (`src/serial.py`)

Multi-part cliffhanger story seasons (owner asked for a Kahani Motion Studio style, 2026-11-29). A season is
planned first (Gemini bible: a secret, 2+ twists set up in earlier parts, characters who hide something and
change), then 3-5 parts (default 4) are written and checked: 60-100 s each, 3-4 scenes, 12-20 beats, recap
"Last time..." from part 2, a cliffhanger last line on every part but the finale, the season cast forced on
every part, and a head-writer score pass (rewrite under 8). Genres alternate `tech_mystery` / `drama`; names
are invented, content 13+ safe. Parts render through `film.produce` with opt-in story fields (`series` chip,
`end_label` card, `freeze` hold + sting, `grade: drama` letterbox/tint/grain from `film/stage.js`).
`python -m src.serial --write`, `--list`, `<season> --part N [--stills]`, `--next [--upload]`.
State: `data/serials/<slug>/season.json` (+ `part-<n>.json`); posted parts go to `serials` in history and
reach playlists/performance through `common.published`. `film.yml` 13:07 UTC (18:37 IST) posts the next part
(category Film & Animation, AI disclosure on); the 05:07 UTC long tale is unchanged. A `pending_upload` part
stops the run until its video ID is reconciled. Guide: `.claude/skills/techpop/sub-skills/serial.md`.
Tests: `tests/test_serial.py`, `tests/test_film_serial.py`.

## Presenter videos (`src/presenter/`) — DISABLED

Owner asked to stop making videos with their face (2026-11-26). Do not run this module or plan presenter content. No workflow calls it; it stays manual-only and unused. Info below is kept for reference.

Face-cam Shorts + long videos with the creator's own face and cloned voice (conspiracy, banned
cartoons, cancelled shows, mysteries, anime / One Piece, movie recs, reviews). Run with
`models/avatar/venv/Scripts/python` (F5-TTS + Wav2Lip live in `models/avatar/`, gitignored).
Source material is only `assets/presenter/webcam_ref.mp4` (12 s, 720p) and `me.jpg`. Per-clip fixes
live in `assets/presenter/presenter.json`. Full guide: `docs/presenter.md`. Tests: `tests/test_presenter.py`.

## Offline tools (no network, no API keys)

Project skill `/techpop` (`.claude/skills/techpop/`, same layout as the youtube skill) routes to:
- `python -m src.planner`: 30-day calendar + idea table in `data/plan/` (rotation comes from `script_gen.pick_category_and_format`; times from the workflow cron; events from `assets/tech_events.json`)
- `python -m src.review`: static audit of config, history, `out/` and `queue/` into `data/plan/audit.md`
- `assets/idea_bank.json` (via `src/ideas.py`): Wikipedia titles with an angle; shown to the writer as unused leads and assigned to evergreen calendar slots. Leads, never facts.
- Preview renders (`--no-upload` or `UPLOAD=false`) do not write posting history. Queue production still records topics.
- Default categories and formats focus on the hidden history of everyday tech. Validate topic performance using actual measurements.
- `python -m src.performance` prepares 48-hour and 7-day measurement rows for published IDs; blank metrics remain unknown.
- Main and queue posting both check media coverage, uniqueness and source credits. Recorded failed reviews block publishing.
- Run `python -m unittest discover -s tests -v` before changing topic, media or upload retry behavior.
- Cartoon films (Tech Pop Tales): `python -m src.film <story>` renders a fully animated original story (title card, acts, per-character voices, "THE MORAL" card). Cast can be people or `species` cat/fox/bear/rabbit/dog/mouse/owl/robot; scenes take `props`, `transition`, stage `enter: later`/`exit`; beats take `move`. `--stills` contact sheet, `--all` every story, `--long` lifts the 175 s Shorts cap, `--workers N` parallel browsers, `--generate "<lesson>"` writes a Gemini story (auto-repaired, errors fed back up to 3 tries). Engines: `--look world` (default) renders the cartoon kit's inked 3D world in `assets/cartoon-kit/film3d/main.js` (three.js sets for all 12 `bg`s, toon materials + paint.js textures, ink/DOF/grade passes, beat-driven camera); `--look flat` keeps the 2D stage in `assets/cartoon-kit/film/main.js`. Both share staging, acting, captions and cards via `film/stage.js` (critters.js, props.js draw the cards). `--upload` posts the film (rendered 1080x1920, AI disclosure on) and records it under `films` in history; `--next` picks the first unposted story. `.github/workflows/film.yml` posts the next one on Wednesdays.
- Explainer films (PlainPaisa-inspired, `docs/plainpaisa-direction.md`): `python -m src.film <name>` on a story in `assets/explainers/` with `"format": "explainer"` renders `--look explainer` (flat stage + muted warm grade + `film/explainer.js` cards: scene `place`/`era`/`era_sub`/`tag`, beat `stat`/`verdict`, question title, THE ANSWER ending). Narrator-only and `sources` are enforced. `assets/explainers/` is not in `--next`/`--all`, so the Wednesday job never posts explainers. Tests: `tests/test_film_explainer.py`.
