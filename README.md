# Tech Pop Daily – hidden history of everyday tech

Creates source-backed technology-history Shorts for YouTube and Instagram. The existing schedule has three slots a day; quality checks can skip a slot. GitHub Actions runs independently of your PC.
Original Mind Pop Facts files are saved in `_original/`.

## What each run does
1. Picks a focused tech-history category and matching story format: everyday hardware, early software, networks, storage or the internet.
2. **News categories:** reads the latest headlines from The Verge, Ars Technica, GSMArena, TechCrunch, Tom's Hardware, Android Authority, 9to5Mac, opens the article and uses only facts from it.
   **Evergreen categories:** uses a Wikipedia article.
3. Gemini writes the script; code checks that every claim has a quote that really appears in the source. Rumours are labelled as rumours; stock topics are information only.
4. Kokoro AI voice, word-by-word captions, background music.
5. Looks for subject-specific Wikimedia archival clips and photos, then Pexels, Unsplash and article images. Results must match the requested object; licenses, credits, coverage and repeated visuals are checked. Documentary layouts preserve the full device and leave safe areas for text.
6. Uploads to YouTube (description with source, credits, AI-voice note, affiliate link) and Instagram Reels (caption, "link in bio" for affiliate).
7. If the writer fails, an unused researched evergreen script from `assets/fallback_tech.json` can be used. An exhausted bank skips the slot instead of automatically repeating a fact.

## Setup
1. **Keys → GitHub repo secrets** (Settings → Secrets and variables → Actions):
   `GEMINI_API_KEY`, `PEXELS_API_KEY`, `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`
   optional: `UNSPLASH_ACCESS_KEY` (unsplash.com/developers), and for Instagram `IG_USER_ID`, `IG_ACCESS_TOKEN`.
   YouTube keys: follow the same steps as before (`get_refresh_token.py`; publish the OAuth app so it does not expire in 7 days).
2. **Instagram:** needs a Business/Creator account linked to a Facebook Page, and a Meta developer app with the `instagram_content_publish` permission.
   Create a long-lived Page access token and put it in `IG_ACCESS_TOKEN`; put the Instagram account ID in `IG_USER_ID`.
   Meta changes API versions; if uploads fail, update `graph_version` in `config.yaml`.
3. **Affiliate:** sign up for Amazon Associates India, set `affiliate.amazon_in_tag` in `config.yaml` (e.g. `yourname-21`).
4. Edit `channel.name`, `handle`, `contact_email` in `config.yaml`.
5. Push to a **private** GitHub repo, then Actions → *Post a Short* → Run workflow, untick Upload first, watch the video from Artifacts, then run with Upload ticked.
6. Posting times (IST): 08:37, 13:37, 20:07. Edit the `cron` lines in `.github/workflows/shorts.yml` (UTC = IST − 5:30).

## Rules the engine follows (keeps the channel monetisable and safe)
- No invented quotes; no celebrity gossip, health or family; celebs only for sourced career/tech facts.
- Stock/company videos: information only, "not financial advice", no buy/sell wording.
- YouTube "synthetic media" flag is on and the description says the voice is AI.
- Only free-licence photos (Pexels, Unsplash, Commons CC/PD) – no Google Images scraping.

## Offline tools (no internet, no keys)
```bash
python -m src.planner      # 30-day calendar + idea table -> data/plan/
python -m src.review       # static audit -> data/plan/audit.md
python -m src.performance  # measurement sheet + report -> data/performance/
python -m unittest discover -s tests -v
```
Add topic ideas in `assets/idea_bank.json` (research leads only; the engine still takes facts from the fetched article).
Inside Claude Code the same tools are wrapped by the `/techpop` skill (`.claude/skills/techpop/`).

## Run locally

Wikimedia Commons supplies photos and archival clips without an API key; explicit
storyboards also use NASA footage. Cache credited sources for reuse before rendering:

```bash
python -m src.media_library fetch "Computer mouse" --photos 3 --videos 1
python -m src.media_library seed out/work_apollo-real-footage-edit/sources.json --subject "Apollo Guidance Computer"
python -m src.media_library status
```

The pipeline searches `data/media/` first, including offline previews. Assets match
their recorded subject; source URLs, credits and licenses stay attached. Coverage
and repetition checks still apply. Pexels remains optional when an existing
`PEXELS_API_KEY` is configured; its API page reported new key issuance paused on
2026-11-07. No stock subscription is required for Commons/NASA sources.

```bash
pip install -r requirements.txt
python -m src.download_models
python -m src.main --no-upload
python -m src.main --offline --fact-id first-iphone --no-upload
```
(Needs Python 3.10+ and ffmpeg.)

Preview renders do not alter posting history or topic rotation. Queue renders
must pass script and media checks before they enter the posting queue. Queued
uploads recheck the file and preserve each platform's successful upload ID so a
partial failure does not repost to that platform on retry.

Fill `data/performance/metrics.csv` from YouTube Studio to compare videos at 48
hours and seven days. The report uses engaged views and subscribers gained, keeps
unmeasured values unknown and compares snapshots at matching ages. No title,
duration or posting time guarantees views.

To publish a specific reviewed file without generating another video:

```bash
python -m src.publish_artifact out/apollo-real-footage-edit.json --check-only
python -m src.publish_artifact out/apollo-real-footage-edit.json
```

The publishing command checks the artifact and saves successful platform IDs in
history; rerunning the same file does not repost to an already successful platform.
Channel About copy in `branding/channel_about.txt` matches the series. Applying
that copy to the live channel is a separate action.

## Researched edits with real archival footage

The project-local `brag` skill (`.agents/skills/brag/SKILL.md`, also available
through `.claude/skills/brag/`) directs animation, transitions and master review.
It adapts selected guidance from
[awesome-claude-video-skills](https://github.com/zhuyansen/awesome-claude-video-skills)
into this Python pipeline. Its references record the primary sources and the
supported shot controls: image `push`/`pull`/`hold` and `cut`/`fade-in`/`dip` transitions.

New renders save a `.contact.jpg`, a `.review.md` beat sheet and a
`.validation.json` beside the MP4. Master checks decode the exported video and
audio, verify size, frame rate and planned length, and measure loudness and true
peak. Failed checks block automatic publication. Inspect sampled frames and watch
the complete video for visual and factual quality; technical checks cannot certify those.

```bash
python -m src.production_review out/apollo-real-footage-edit.json
```

Documentary mode preserves complete objects, uses gently eased image motion,
fits text using bundled fonts and exports H.264 at CRF 18 with BT.709 tags.
`visuals.animated_edit: true` gives every new video an automatic motion/transition/
effect package, with per-shot overrides in storyboards.
Improved source material is still needed to recover detail absent from an archive.

The Apollo edit uses NASA launch and Moon footage plus actual guidance-computer,
DSKY and core-rope-memory photographs. Its storyboard records the source pages,
licenses and exact clip in-points; the downloaded sources and voice timings stay
in `out/work_apollo-real-footage-edit/` for review.

```bash
python -m src.storyboard assets/apollo_storyboard.json --download-only
python -m src.storyboard assets/apollo_storyboard.json --render-only
```

Output: `out/apollo-real-footage-edit.mp4`, its cover, and a JSON containing source
credits and shot durations. This render command never uploads or changes posting
history. Use a new storyboard name when changing narration so cached audio cannot
be mistaken for the new script.
