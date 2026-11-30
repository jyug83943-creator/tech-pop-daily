# Tech Pop Daily – hidden history of everyday tech

PlainPaisa is the requested storytelling reference for original technology
explainers: concrete questions, everyday consequences, visible mechanisms and
earned payoffs. See [the reference and production direction](docs/plainpaisa-direction.md)
and [long-video concepts with standalone Short angles](assets/plainpaisa_concepts.json).
The automatic writer and editor use `content_strategy.storytelling_rules`.

Every new render uses the shared creative package by default: full-screen 9:16
imagery, animated host/props, captions, image/camera motion, transitions, visual
effects and narration-timed sound. Both the normal pipeline and storyboards use
the same presets and review gate.

```bash
python -m src.main --no-upload --keep-work
python -m src.creative presets
python -m src.creative init assets/my-short.json --topic "Computer mouse" --preset playful-tech
```

The starter is a safe draft: fill its source records, assets and narration before
rendering. For a complete reusable example, see `assets/apollo_fullscreen_storyboard.json`.
Style settings live in `assets/creative_presets.json`; project defaults are in
`config.yaml`, with optional per-storyboard `creative` overrides. Props select
automatically from the topic (chip, mouse, network or screen).

Each preset also supplies reusable camera movement, transition rhythm and caption
styling. `kinetic-tech` is crisp, `cinematic-tech` is restrained, and `playful-tech`
uses livelier movement with shorter caption groups. Both rendering paths use the
same settings. Override `editing` / `captions` in `config.yaml`, or those sections
under a storyboard's `creative` object. Per-shot `motion`, `zoom_amount`,
`transition` and `effect` take precedence; `hold` works on photos and footage.
See [the reusable production controls](.agents/skills/brag/references/reusable-production.md).

Automatic reels choose a coordinated new style per run: bundled font, bright
accent palette, caption entrance/pattern, transitions, cartoon staging and narrator.
Consecutive automatic reels avoid repeating those recipe ingredients; the full
recipe is saved with the artifact and in recent posting history. The default uses
full-screen images without blurred cards or a repeated vignette. Cartoon poses,
expressions and left/right staging change at each image cut, with schematic props
chosen from that sentence and a special reaction on the humor beat.

Style changes also alter the art direction. **Bold editorial** uses a filled
opening headline and centred uppercase captions. **Museum documentary** uses
left-aligned natural-case captions, an unboxed title and quiet gallery staging.
**Comic explainer** uses an underlined title, short caption beats and larger toon
staging. The title clears after the hook to give the footage more space; the
channel handle and series badge remain. Each direction has its own transition
family, with a different per-reel combination of fonts, colors and entrances.

Incoming `slide-left`, `slide-right` and `dissolve` transitions reveal the next
picture over the previous shot's last frame, inside the incoming shot's duration.
They preserve narration, caption and cartoon timing without overlapping speech.

```bash
python -m src.creative catalog --count 1000 --output out/style-catalog-1000.json
python -m src.editing_check
```

The catalog contains design combinations, not 1,000 researched facts. Topic
selection uses 64 research leads across all active categories. The editorial
focus is the surprising reasons everyday technology looks and works this way,
with a short device-specific joke as the signature. Measure 48-hour and 7-day
results before treating a niche, style or joke as a proven performer.

Set `creative.vary_each_reel: false` to keep a fixed project recipe. A storyboard
can use `creative.vary_style: false`, or override specific caption/edit/cartoon
settings. Existing cached voice is preserved and recorded accurately; an explicit
change to the narrator requires a new storyboard name.

The daily cloud runner makes at most three generation attempts when a quality gate
rejects a topic before any upload. A partial or uncertain upload is never retried
as a fresh video. Rejected artifacts remain available for review. Media planning
deduplicates source URLs as well as provider IDs, so a library copy and a Commons
result cannot silently count as different pictures.

Quality retries exclude topics already rejected during that run, including a due
multipart episode. The episode remains pending for a future slot while the retry
tries a standalone story. Successful platform IDs are saved immediately, before
starting another upload, so an interrupted Instagram upload retains YouTube's ID.
Missing YouTube credentials fail the requested upload; missing optional Instagram
credentials are recorded while YouTube continues.

Automatic edits split narration lines longer than five seconds into visual beats
at recorded word boundaries. The WAV and word timestamps stay unchanged; each
beat keeps its source evidence. Recent archival assets may be reused across reels
when the fresh pool is exhausted, while the within-video uniqueness gate remains
enabled. An insufficient archive still blocks publishing.

Bot workflows use `python -m src.sync_state` after committing state. Concurrent
JSON changes are merged against their common base, preserving independent upload
receipts. Conflicting IDs or non-JSON conflicts require manual resolution. Run
summaries show the actual quality blockers and Instagram credential errors.

Every new automatic reel checks fresh Google search trends for `discovery.region`
(default `IN`). Only terms directly supported by the topic and narration can
influence its hashtags; these are search signals, not YouTube trend rankings.
Missing, stale or unrelated trends leave topic-specific tags in place. Add only
verified, relevant handles to `discovery.verified_mentions` to include a mention.

Each render saves a `.posting.md` pack containing the actual description,
hashtags, search tags, first comment, Instagram caption and music handoff.
Trending commercial songs must be selected in the platform's Shorts/Reels audio
picker before posting; the Data API uploader cannot select a native sound.
Automatic masters retain original or supplied licensed music under narration.
Comments reply within the viewer's thread; automatic discussion comments and
replies require the separate Google authorization described below. These tools
support real conversations; no view or engagement outcome is guaranteed.

Comment automation adds a topic-specific discussion comment after new YouTube
uploads and checks for eligible viewer replies every two hours (up to five writes
per run and twenty per UTC day). It replies to simple thanks, laughter and source
requests; factual questions and corrections stay for a personal answer. It checks
channel ownership and prior replies, and journals pending writes before sending.
Only videos published since `comments.start_date` are eligible automatically.

Google requires separate commenting access. Run locally once:

```bash
python get_refresh_token.py --comments --github-repo jyug83943-creator/tech-pop-daily
```

Sign in as the channel owner. This saves `YT_COMMENTS_CLIENT_ID`,
`YT_COMMENTS_CLIENT_SECRET` and `YT_COMMENTS_REFRESH_TOKEN` directly to GitHub;
upload credentials stay separate. Until authorization is complete, cloud summaries
explicitly report that commenting is inactive. `python -m src.comments` is a dry
run; `--apply` performs writes. Pinning is manual because the
[YouTube comment API](https://developers.google.com/youtube/v3/docs/comments)
does not expose a pin operation. Artifact metadata also suggests an existing
related channel video; apply that in the
[Studio Related Video field](https://support.google.com/youtube/answer/14075157).

The 22–30 second four-part arc and retention thresholds are experiment targets.
`src.performance` prepares 48-hour, 72-hour and seven-day measurements and suggests
edits from actual observations; it never fills missing analytics with guesses.

`visuals.fullscreen` fills the portrait canvas by cropping without stretching.
Explicit storyboards can set `crop_position: [0.7, 0.5]` on a sentence to favor
the right side of a source; values run from 0 (left/top) to 1 (right/bottom).
Inspect important historical details after cropping.

Automatic review reads the rendered cartoon track, caption events and measured
sound-level record, checks the full MP4 for freezes/black gaps/audio problems,
and reviews script/visual source coverage. Missing required features or failed
master checks block direct and queued publishing, including older artifacts
that lack production evidence. Each render retains `.validation.json`,
`.review.md` and `.contact.jpg`. Factual interpretation, crop quality and caption
readability still need visual/editorial review.
Review also saves a file fingerprint; replacing the MP4 invalidates its publishing
review. Running the review command refreshes the saved artifact report.

```bash
python -m src.storyboard assets/apollo_fullscreen_storyboard.json --render-only
python -m src.production_review out/apollo-fullscreen-master.json
python -m src.publish_artifact out/apollo-fullscreen-master.json --check-only
```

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

Uploaded videos are automatically removed from local `out/` and `queue/posted/`
after successful upload IDs are saved for YouTube and, when enabled, Instagram.
Missing credentials and partial uploads keep the MP4 for retry. Preview videos,
waiting queue files, work folders, reusable media, metadata, credits and review
records are preserved. GitHub Actions retains its existing seven-day artifact copy.
Cleanup uses local upload receipts; it does not check whether a remote video was
later removed or finished processing. It permanently deletes eligible local MP4s.

Clean up older uploaded videos with:

```bash
python -m src.cleanup          # preview eligible files and storage savings
python -m src.cleanup --apply # delete eligible uploaded MP4s
```

Set `cleanup.enabled: false` to stop automatic cleanup. Set
`cleanup.require_instagram: false` to delete after YouTube succeeds even when
Instagram is enabled; this removes the local file needed for an Instagram retry.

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

The supplied cartoon-short-kit is preserved in `assets/cartoon-kit/` and integrated
through `src/cartoon.py`. New renders combine a toon character, frame-timed gestures,
3D device animation, archival imagery, animated captions and narration-led sound
effects. `cartoon.enabled` controls this layer. The project skill is
`.agents/skills/cartoon-audio-short/SKILL.md` (with a Claude entrypoint too).

On a fresh machine, install Node 22.6+, run `npm install`, then
`npx playwright install chromium`. GitHub Actions installs its browser automatically.
Preview the character looks before rendering the complete animation:

```bash
python -m src.cartoon out/work_apollo-brag-preview --stills
python -m src.storyboard assets/apollo_brag_storyboard.json --render-only
```

The original soldier story remains a reference, not a researched story to publish.
The hybrid tech scene uses its actual Pen/cast, texture, motion and Three.js code.
The missing mixer is supplied locally: music is measured at half the narration's
gated RMS, SFX are capped below the voice, and narration is never retimed.

Growth suggestions from the supplied ScaleLab, vidIQ, Metadata Reactor and ViiTor
articles are applied as an editorial/measurement workflow, not fixed claims about
the recommendation system. New review notes include a mobile hook/caption/loop
checklist. `python -m src.performance` tracks retention, engaged views, subscriber
conversion and controlled variants at the same age. Blank data remains unknown.
The source notes and boundaries live in the `brag` skill's growth reference.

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

## Cloud validation

Every push and pull request runs `Validate production system`: regression tests,
FFmpeg/font checks, every rotating grade/frame combination, and real Chromium
renders of all five animated props (including coffee). It uses
no publishing credentials. Download `production-system-check` from the Actions run
for the contact sheets and JSON evidence. Run `python -m src.cloud_check` locally
for the same smoke check. Browser dependencies are pinned in `package-lock.json`;
install them with `npm ci` and `npx playwright install chromium`.

For a complete cloud preview, manually run `Post a Short` with **upload unchecked**.
The three daily publishing slots keep their existing schedule and review gates.

## Cartoon films (Tech Pop Tales)

Fully animated story films with a lesson, separate from the sourced news Shorts. The default `world` look uses the
cartoon kit's inked 3D world (three.js sets, painted textures, ink outlines, depth of field, gliding camera) with the
cast as 2D cards; `--look flat` renders the painted 2D stage.

```bash
python -m src.film --list
python -m src.film fox-password --stills        # look check of key moments
python -m src.film fox-password                 # out/film_fox-password.mp4 + .json + cover
python -m src.film fox-password --look flat     # the older flat 2D stage instead of the inked 3D world
python -m src.film --all                        # render every story
python -m src.film --generate "why checking before sharing matters"   # needs GEMINI_API_KEY
```

A story is JSON:
- `cast`: name, caption colour, Kokoro `voice`, `speed`, `pitch`, `species` (`human` default, or cat, fox, bear,
  rabbit, dog, mouse, owl, robot) and `outfit` (people: tunic, skin, hair, cap, dress, apron, beard, toga, stout;
  animals and robots: fur, belly, tunic as a vest, scarf, hat, glasses).
- `scenes`: `bg` (meadow, forest, town, workshop, desert, shore, mountain, space, castle, library, farm, underwater), `time` (day, dawn, sunset, night,
  storm), `weather` (rain, snow, fireflies, leaves, sparkles, lightning), `transition` (fade, iris, wipe, slide),
  `props` (20 kinds such as clock, chest, computer, phone, campfire, signpost with a label; `layer` back/front),
  `stage` (who stands in which slot; `"enter": "later"` waits off stage, `"exit": true` walks off at the end).
- `beats`: one spoken line each with `emotion`, optional `emote` bubble, camera `shot`, `pose`, `react`
  (other characters' faces) and `move` (`{"bolt": "center"}`, or `"off"` to walk away).

Characters walk on when new to a scene, turn to face whoever is talking, gesture by emotion and lip-sync to
estimated word timing; the camera pushes in on speakers and shakes on shocks and lightning. Voices are cached per
line and never retimed; frames are cached and rendered by several headless browsers in parallel.
Scene changes reveal the incoming picture over the outgoing scene's final frame
in at most ten frames, with captions drawn above the transition. They add no
time or fade through black. The pause before the moral holds the final scene
and its speaker framing instead of jumping back to the opening.
Run `python -m unittest discover -s tests -v` after changing the timeline, blocking or story validation.
