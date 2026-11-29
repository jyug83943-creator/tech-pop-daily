# Serial stories: multi-part cliffhanger Shorts

Date: 2026-11-29. Status: draft, waiting for owner approval.

## Intent and why

The owner wants the channel to work like the Instagram page @kahanimotionstudio ("Stories crafted like
cinema. Animated tales, unexpected twists"): animated story Shorts released in numbered parts, each part
ending on a cliffhanger so viewers subscribe to see the next one. The goal is growth (subscribers first,
see CLAUDE.md targets), so the serial format exists to turn one-off viewers into returning subscribers.

The owner asked for "a story creator": a tool that writes interesting stories with secrets, twists and
characters who develop, and does so on its own, every day.

## Decisions the owner made

- Genre: BOTH tech mysteries (vanished inventor, secret AI lab, a password nobody should know) AND
  general drama (village secrets, betrayal, revenge, ghosts), on this channel (@TechPopDaily).
- Approach 1 (below): a season writer on the existing cartoon engine (`src/film.py`), plus a drama look
  on the current renderer. Voting ("you decide what happens next") and a new illustrated engine come later.
- Standing rules still apply: no face/presenter videos, AI-voice disclosure on, no invented facts or quotes
  about real people or companies.

## Approaches considered

1. **Season writer on the existing cartoon engine (picked).** Gemini plans a whole season up front
   (secret, twists with their setups, character arcs), then writes each part as a short film the current
   renderer already knows how to draw and voice. Fastest to ship; reuses voices, cast book, critic loop,
   upload and workflow. Trade-off: the picture stays the cartoon look, not hand-drawn.
2. Approach 1 plus viewer voting at each cliffhanger (comment A or B, both branches pre-planned). Adds
   comment engagement, but at 14 subscribers votes are near zero and each part waits a day for votes.
   Deferred until comments come in.
3. A new hand-drawn poster-style engine like Kahani's. Closest look, weeks of work before the first post.
   Deferred; revisit if the channel grid still reads too cartoony.

## Goals

- A season writer: one command writes a complete 3-5 part season (default 4) that is planned before any
  part is written, so twists are set up early and paid off fairly.
- Every story has: a central SECRET (what it is, who knows it, who hides it, when it comes out), at least
  2 TWISTS each with a setup planted in an earlier part, characters with a WANT, a FLAW and something they
  HIDE, and at least one character who visibly changes across the season.
- Every part except the last ends on a cliffhanger; the last part pays off the secret and every twist.
- Each part is a vertical Short of 60-100 s spoken (inside the 175 s `MAX_SECONDS` cap), rendered by the
  existing `film.produce` pipeline.
- Part 2+ opens with a one-line narrator recap ("Last time: ...", at most 12 words) so a new viewer can follow.
- A drama look: letterbox bars, darker graded picture, film grain, a freeze frame on the cliffhanger line
  with a sting sound, and a "TO BE CONTINUED / PART 3 TOMORROW" end card in place of "THE MORAL".
- Daily posting without the owner: one part per day; a new season starts automatically when the last one ends.
- Genres alternate season by season: tech mystery, then drama, then tech mystery...

## Non-goals

- Viewer voting / branching (approach 2).
- A new drawing engine (approach 3).
- Long-form (4-6 min) serial episodes; the 10:37 IST long Tech Pop Tales slot stays as it is.
- A Hindi edition of serials.
- Changing the daily fact Shorts pipeline (`src/main.py`).

## Anti-goals (would count as failure even if it runs)

- Cheating cliffhangers: the next part undoes the cliffhanger with "it was a dream", "it was nothing", or
  ignores it. Every cliffhanger must be answered in the first scene of the next part.
- Twists from nowhere: a reveal with no setup in an earlier part.
- Parts that only make sense if you saw every earlier part (the recap line plus the opening scene must
  carry a new viewer).
- A serial that stalls half-way: a failed render or upload must retry the same part next run, never skip
  it and never start a new season while one is unfinished.
- Real people, real companies or real events turned into fiction. Tech mysteries use invented companies,
  products and places.
- Content unsafe for a 13+ audience: no gore, no sexual content, no self-harm, no slurs; peril, threats,
  betrayal, spooky ghosts and mild danger are fine.

## Constraints from the existing code

- Story format is `film.py`'s: `cast`, `narrator`, `scenes[]` with `bg`, `time`, `weather`, `stage`,
  `beats[]` (one spoken line, 3-40 words, emotion/emote/shot/pose/react/move). `film.validate` and
  `film.repair` must pass for every part. Enums (BACKGROUNDS, TIMES, WEATHER, EMOTIONS, SPECIES, PROPS...)
  are fixed by the renderer; drama has to be told with what exists (night, storm, lightning, lantern,
  library, castle, workshop, computer, phone, chest...).
- `film.produce` caps a film at 175 s unless `long_form`; parts must stay under it.
- `film.metadata` and the closing card assume a moral ("THE MORAL"). Serial parts replace that with the
  cliffhanger end card; `story["moral"]` stays required by `validate`, so a part fills it with its end-card
  text (see below) or validate grows a serial exception (builder's call, keep the tale path unchanged).
- Voices are Kokoro; a returning character keeps the same voice/look across parts through `film_cast`
  (cast book) or by copying the season cast into every part.
- `.github/workflows/film.yml` runs daily at 05:07 UTC (long tale) and 13:07 UTC (short tale, posts as a
  Short). Uploads use the upload-only refresh token.
- `data/history.json` records `films`; uploads use the pending-flag pattern in `film.upload_film`.

## Design

### Season bible (planned first)

`src/serial.py` asks Gemini (`script_gen.gemini_json`, schema-constrained, like `film.BIBLE_SCHEMA`) for a
season bible:

- `title` (under 6 words), `genre` (`tech_mystery` | `drama`), `logline` (curiosity-first, under 12 words),
  `parts` (3-5, default 4)
- `secret`: what it is, who knows it, who is hiding it and why, the part it is revealed in (last or
  second-to-last)
- `twists[]`: `reveal`, `reveal_part`, `setup`, `setup_part` (setup_part < reveal_part), at least 2
- `characters[]`: name, species, want, flaw, `hides` (what they keep from the others), voice_style,
  `arc` (one line per part: where they stand emotionally)
- `part_plan[]`: per part, what happens, the question it opens, the `cliffhanger` line and its kind
  (`reveal`, `danger`, `betrayal`, `unanswered_question`, `arrival`), and how the next part answers it
- `ending`: how the secret lands and what each character has become

Code checks the bible before any part is written (one retry with the problems fed back, like
`film.generate_story`): every twist's setup comes earlier than its reveal; the secret's reveal part is the
last or second-to-last; every non-final part has a cliffhanger and an answer; at least one character's arc
changes between first and last part; part count in range.

### Parts (written one at a time from the bible)

For each part Gemini gets the bible, the previous parts' scripts (or summaries) and the part brief, and
returns a story in `film.STORY_SCHEMA` shape. Each part:

- 3-4 scenes, 12-20 beats, 60-100 s spoken; first line is a hook (part 1) or the recap (part 2+), and the
  first scene of part 2+ answers the previous cliffhanger.
- The final beat of a non-final part is the cliffhanger line (narrator or character), checked with
  `shorts_playbook.ending_is_cliffhanger` where it fits, plus the bible's planned line.
- Plants the setups the bible assigns to this part and pays off the reveals assigned to it.
- Same cast ids, names, voices and outfits in every part (copied from part 1 / the bible).

Then the existing critic pass with serial scores: `hook`, `secret`, `twist` (surprising and fair),
`cliffhanger`, `characters`, `stakes`. Any score under 8 gets one punch-up rewrite (same rule as
`film.CRITIC_PASS`).

All parts are written when the season starts (so the season is consistent and reviewable before part 1
posts) and saved to `data/serials/<season>/part-<n>.json` plus `season.json` (bible, state).

### Craft rules given to the writer (both genres)

- Open part 1 inside the mystery, not with "once upon a time".
- Every character hides something; the secret is discovered through what characters do and drop, not
  through the narrator explaining it.
- Each part raises the stakes once and turns once (a "but" or a reveal).
- The narrator is a cinematic storyteller (low, measured, dry), not a kids' host; no morals preached.
- Dialogue carries the scenes; narrator about 1 line in 3.
- Tech mystery: invented companies, apps, labs and cities; tech is the device of the plot (a deleted log,
  a cloned voice message, a locked phone, a hidden server room).
- Drama: villages, families, old houses, inheritances, rivals, a stranger who arrives, ghosts kept spooky
  not gory.

### Look and cards (rendered by the existing engine)

- Spec gains `grade: "drama"` (and a per-season `tint` rotating night-blue / amber / green-noir so seasons
  look different in the grid, per the "fresh look every Short" rule). `film3d/main.js` and the flat
  engine read it: letterbox bars, cooler/darker grade, grain, vignette. Cartoon tales without the flag
  render exactly as today.
- Title card shows the season title plus a `PART 2 OF 4` chip.
- The last beat of a non-final part holds as a freeze frame (about 1 s) with a sting (low boom + short
  riser from the existing synth or `sfx_library`).
- End card replaces THE MORAL: `TO BE CONTINUED` + `PART 3 TOMORROW · FOLLOW SO YOU DON'T MISS IT`.
  Final part: `THE END` + `A NEW STORY STARTS TOMORROW`. The narrator reads the card's question line
  instead of "The moral of the story".

### Metadata

- Title: `<Season title> | Part 2` (fits the 60-character rule in `shorts_playbook`), final part
  `<Season title> | Final Part`.
- Description: logline, "Part 1: <url>" and the previous part's URL, the AI disclosure line, 3 hashtags
  (`#shorts`, `#mystery` or `#story`, `#techpoptales`).
- `pinned_comment`: a guess prompt about the mystery ("Who do you think deleted the log?").
- Each season gets a playlist through the existing playlists step if it fits; otherwise the playlist
  link is a manual Studio step logged in the output JSON.

### Posting and state

- `season.json` holds the part list with `video_id`, `published_at`, `pending_upload` per part (pattern
  from `film.upload_film` and `episodes.py`). History records seasons under `serials` in
  `data/history.json`.
- `python -m src.serial --next [--upload]`: post the next unposted part of the active season; if there is
  no active season, write a new one (genre alternating from the last one) and post its part 1. Never more
  than one part per run; never a new season while a part is unposted.
- `python -m src.serial --write [--genre tech_mystery|drama] [--idea "..."]`: write a season only.
- `python -m src.serial <season> --part N [--stills]`: render one part for review.
- `film.yml`'s 13:07 UTC (18:37 IST) short slot switches from short tales to `src.serial --next --upload`.
  The 05:07 UTC long tale slot is unchanged. The save step also adds `data/serials`.
- Idea seeds: two lists in `src/serial.py` (tech mystery premises, drama premises) used in order, like
  `film.LESSON_IDEAS`; `--idea` overrides.

### Measurement

Record per part in history: season, part number, genre. The existing `performance.py` rows then show
views per part; the serial signal to watch is part-2 views / part-1 views (how many came back), and
subscribers gained per part in Studio. Success is the CLAUDE.md per-video goal (10-20k median over 10
Shorts) plus that return ratio going up season over season.

### Tests

`tests/test_serial.py` with an injected `ask` (no network), like `tests/test_film*.py`: bible checks
(setup before reveal, cliffhanger per part), parts pass `film.validate`, cast stays the same across parts,
end card text per part, `--next` state machine (resume after a failed upload, no new season mid-season,
genre alternation), metadata title format. The film workflow's test step pattern becomes
`test_film*.py` plus `test_serial.py`.

## Left to the builder

- Whether serial parts reuse `film.validate` with a serial exception for `moral`, or fill `moral` with
  the end-card line; keep the tale path unchanged either way.
- Exact grade values, grain strength and bar height (check a frame against the channel grid).
- Whether the freeze frame is done in the browser engines or with ffmpeg after rendering.
- Whether the season playlist can use `src/playlists.py` as is.
- Whether the upload token's scope allows editing an earlier part's description to add the next part's
  link; if not, rely on the playlist and the pinned comment.
