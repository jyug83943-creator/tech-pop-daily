# Serial Stories Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A season writer that plans and writes 3-5 part cliffhanger story seasons (tech mystery / drama), renders each part as a drama-graded vertical Short with the existing cartoon engine, and posts one part per day.

**Architecture:** New `src/serial.py` owns the season bible, part writing, checks, state (`data/serials/<slug>/season.json`), metadata and `--next` posting. `src/film.py` gains small, opt-in story fields (`end_label`, `freeze`, `grade`, `tint`) so a serial part renders through the unchanged `film.produce`; tales without those fields render exactly as today. The drama look is a 2D pass in `assets/cartoon-kit/film/stage.js` `overlays`, shared by both engines.

**Tech Stack:** Python 3.12, unittest, Gemini via `script_gen.gemini_json`, Kokoro TTS, headless Chromium canvas engines, ffmpeg.

**Spec:** `docs/superpowers/specs/2026-11-29-serial-stories-design.md`

## Global Constraints

- Genres: `tech_mystery`, `drama`; alternate season by season, first season `tech_mystery`.
- Parts per season: 3-5, default 4. One part posted per run, one run per day (13:07 UTC slot).
- Part length: 60-100 s spoken, 3-4 scenes, 12-20 beats; must stay under `film.MAX_SECONDS` (175).
- Part 2+ first beat is the narrator recap starting "Last time", at most 14 words.
- Every non-final part's last beat passes `shorts_playbook.ending_is_cliffhanger([text])`.
- Bible: at least 2 twists, each `setup_part < reveal_part`; secret `reveal_part` is the last or second-to-last part.
- Critic scores `hook, secret, twist, cliffhanger, characters, stakes`; any score < 8 triggers one punch-up rewrite.
- End cards: non-final `TO BE CONTINUED` / `PART {n+1} TOMORROW · FOLLOW SO YOU DON'T MISS IT`; final `THE END` / `A NEW STORY STARTS TOMORROW`.
- Title chip: `PART {n} OF {total}`. Upload title: `{season title} | Part {n}`, final `{season title} | Final Part`, at most 60 characters.
- Hashtags exactly: `#shorts`, then `#mystery` (tech_mystery) or `#story` (drama), then `#techpoptales`.
- Tints rotate per season: `night_blue #3a5a9a`, `amber #b07a30`, `green_noir #3f7a5a`; no two consecutive seasons share one.
- Content: invented companies/products/places only, 13+ safe (no gore, sexual content, self-harm, slurs). AI disclosure on (`contains_synthetic_media: True`, `film.DISCLOSURE` in description).
- Never start a new season while a part of the active one is unposted; a `pending_upload` part raises instead of re-uploading.
- No network in tests: every Gemini / upload call is injectable.

## Review Focus

- Gemini returns a part whose cast differs from part 1 (renamed, new voice): the part must be forced back to the season cast, not rejected forever. Test in Task 4.
- A run crashes between upload and saving the video id: next run must refuse (pending flag) rather than post the part twice. Test in Task 5.
- A season title long enough that `| Final Part` overflows 60 chars: the season title is trimmed on a word boundary, suffix kept. Test in Task 5.
- The cartoon tale path (no serial fields) changes output: `story_brief`, `build_timeline` and `effects` must be byte-identical for an existing story. Test in Task 1 and Task 3.
- All parts of a season fail to write (Gemini down): nothing is saved as an active season, so the next run retries cleanly. Test in Task 4.

---

### Task 1: Opt-in serial fields in `film.py`

**Files:**
- Modify: `src/film.py` (`build_timeline` ~633-699, `effects` ~717-779, `_ending_line` ~582)
- Test: `tests/test_film_serial.py`

**Interfaces:**
- Produces: story fields read by `film`: `series` (already read for the title chip), `end_label` (str, replaces "THE MORAL"), `cta` (already read), `freeze` (bool: hold the last beat 1.0 s before the end card), `grade` ("drama" or absent), `tint` (#rrggbb). Spec gains `spec["grade"]`, `spec["tint"]`, `spec["freeze"] = {"a": frame, "b": frame}`; `spec["moral"]["label"] = story["end_label"]`.
- `_ending_line(story)` returns `story["moral"]` verbatim when `story.get("end_label")` is set.
- Constant `FREEZE_SECONDS = 1.0`.

- [ ] **Step 1: Write failing tests** in `tests/test_film_serial.py` using `film.load_story(film.STORIES / "clocktower-bo.json")` and fake `voices = {"durations": {...every key 2.0}}`:
  - `test_tale_timeline_unchanged`: spec of the plain story has no `grade`, `tint`, `freeze` keys and `moral.label == "THE MORAL"`.
  - `test_end_label_and_series_chip`: with `series="PART 2 OF 4"`, `end_label="TO BE CONTINUED"`: `spec["title"]["series"] == "PART 2 OF 4"`, `spec["moral"]["label"] == "TO BE CONTINUED"`.
  - `test_freeze_inserts_hold`: with `freeze=True`, `spec["freeze"]["b"] - spec["freeze"]["a"] == round(film.FREEZE_SECONDS * film.FPS)`, `freeze.a` equals last scene's `b`, and `spec["moral"]["a"] >= spec["freeze"]["b"]`; total is longer than the plain story's by `FREEZE_SECONDS` (±1 frame).
  - `test_grade_passes_through`: `grade="drama"`, `tint="#3a5a9a"` appear in spec.
  - `test_ending_line_serial`: `_ending_line({**story, "end_label": "THE END", "moral": "Who lied?"}) == "Who lied?"`.
  - `test_drama_effects_no_happy_chime`: `effects(spec, total)` for a drama spec differs from the tale's in the window after `moral.a` (sting replaces the chime) and has non-zero energy at `freeze.a`.
- [ ] **Step 2: Run** `python -m unittest tests.test_film_serial -v` → FAIL.
- [ ] **Step 3: Implement.** In `build_timeline`, after the scene loop: if `story.get("freeze")`, `freeze_a = t; t += FREEZE_SECONDS`, then the existing `moral_start = t + .9`. Add `grade`/`tint`/`freeze` to spec only when present. `moral.label`: `story.get("end_label") or (existing choice)`. In `effects`: when `spec.get("grade") == "drama"`, skip the final major-key `phrase` and place a sting at `moral.a` (low 55 Hz `_tone` boom, decay ~3, plus a 0.6 s noise riser ending on it); when `spec.get("freeze")`, place a hit (70 Hz `_tone` + short noise burst) at `freeze.a / FPS`.
- [ ] **Step 4: Run** `python -m unittest tests.test_film_serial tests.test_film tests.test_film_auto tests.test_film_explainer tests.test_film_extras -v` → PASS.
- [ ] **Step 5: Commit** `feat(film): opt-in end label, freeze hold and drama grade fields`.

### Task 2: Drama look and freeze in the engines

**Files:**
- Modify: `assets/cartoon-kit/film/stage.js` (`overlays`, `moralCard`), `src/film.py` (`produce`: freeze frame copy)
- Test: `tests/test_film_serial.py`

**Interfaces:**
- Consumes: `spec.grade`, `spec.tint`, `spec.freeze` from Task 1.
- Produces: `film.apply_freeze(frames_dir: Path, freeze: dict) -> int` (copies `f{a:04d}.jpg` over every frame in `[a, b)`, returns count). Called in `produce` right after frames are drawn or reused, before ffmpeg.

- [ ] **Step 1: Failing test** `test_apply_freeze_copies_frames`: temp dir with `f0000..f0009.jpg` holding distinct bytes, `apply_freeze(dir, {"a": 3, "b": 7})` returns 4 and `f0003..f0006` all equal `f0003`'s bytes, `f0007` untouched.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement** `apply_freeze`; call it in `produce` when `spec.get("freeze")`. Frame numbering is `f%04d.jpg` (zero-based, as `draw_frames` writes; check `draw_frames` and match it).
- [ ] **Step 4: Engine pass.** In `stage.js` add `dramaPass(f)` called first in `overlays` when `spec.grade === 'drama'` (before cards and captions):
  - tint: `globalCompositeOperation='multiply'`, fill `spec.tint` at alpha 0.35, then `'source-over'`;
  - darken: `rgba(0,0,0,.18)` full frame;
  - vignette: radial gradient centre (540,960), inner r 500 transparent, outer r 1250 `rgba(0,0,0,.55)`;
  - grain: 1400 specks of 2x2 px from `rnd(f * 7919 + 1)`, white/black alternating at alpha .06;
  - bars: black 0..110 and H-110..H.
  `moralCard`: when drama, label box fill `#e8453c` with white label text, and `overlays` skips `weather('sparkles')`. Captions already sit above y 1700 and stay inside the bars; keep the progress bar drawn last (on top of the top bar).
- [ ] **Step 5: Visual check.** Copy `assets/stories/clocktower-bo.json` to the scratchpad with `series`, `end_label: "TO BE CONTINUED"`, `cta`, `freeze: true`, `grade: "drama"`, `tint: "#3a5a9a"` added; run `python -m src.film <that file> --stills`; open the contact sheet; confirm bars, tint, grain, red end label, readable captions. Repeat once with `--look flat`.
- [ ] **Step 6: Run** film tests → PASS. **Commit** `feat(film): drama grade pass, red end card and freeze hold`.

### Task 3: Shared format rules + season bible

**Files:**
- Modify: `src/film.py` (`story_brief`)
- Create: `src/serial.py`
- Test: `tests/test_serial.py`, `tests/test_film_serial.py`

**Interfaces:**
- Produces in `film.py`: `format_rules(n: dict, max_cast: int) -> str`, the enum/stage/beat rules block now inside `story_brief` (cast/species/outfit/voices, scenes/beats counts, movement, reactions, props, bg/time/weather/transition, emotion/emote/shot/pose). `story_brief` keeps its moral/title/fiction lines and calls it; output byte-identical.
- Produces in `serial.py`: `GENRES`, `PARTS_DEFAULT = 4`, `PARTS_RANGE = (3, 5)`, `TINTS = {"night_blue": "#3a5a9a", "amber": "#b07a30", "green_noir": "#3f7a5a"}`, `CLIFF_KINDS = ("reveal", "danger", "betrayal", "unanswered_question", "arrival")`, `IDEAS = {"tech_mystery": [...], "drama": [...]}` (10 one-line premises each, invented names only), `BIBLE_SCHEMA`, `bible_prompt(genre: str, idea: str, parts: int) -> str`, `check_bible(bible: dict) -> list[str]` (empty = OK).
- Bible fields (schema-required): `title, genre, logline, parts, secret{what, who_knows, who_hides, why, reveal_part}, twists[{reveal, reveal_part, setup, setup_part}], characters[{name, species, want, flaw, hides, voice_style, arc[]}], part_plan[{part, events, question, cliffhanger, cliff_kind, answer_next}], ending`.

- [ ] **Step 1: Failing tests.**
  - `test_story_brief_unchanged` (film): compare `film.story_brief("short")` and `("long")` to strings captured from the current code before the refactor (save them as `tests/fixtures/story_brief_short.txt` / `_long.txt` first, from the unmodified function).
  - `test_check_bible_ok`: a hand-built valid 4-part bible fixture (in the test file) → `[]`.
  - `test_check_bible_twist_setup_after_reveal` → one problem naming the twist.
  - `test_check_bible_fewer_than_two_twists`, `test_check_bible_secret_revealed_too_early` (reveal_part 2 of 4), `test_check_bible_missing_cliffhanger` (part 2 plan with empty `cliffhanger`), `test_check_bible_parts_out_of_range` (6), `test_check_bible_no_arc_change` (every character's first and last arc entries equal), `test_check_bible_bad_genre`.
  - `test_bible_prompt_mentions_rules`: prompt contains the genre, the idea, "invented", "13+" and the part count.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** `bible_prompt` carries the spec's craft rules (open inside the mystery, everyone hides something, secret discovered through actions, one stake-raise and one turn per part, cinematic dry narrator, no morals, dialogue ~2 of 3 lines) plus the genre paragraph (tech mystery devices; drama settings) and the 13+ / invented-names rule.
- [ ] **Step 4: Run** → PASS. **Commit** `feat(serial): season bible schema, prompt and checks`.

### Task 4: Writing the parts

**Files:**
- Modify: `src/serial.py`
- Test: `tests/test_serial.py`

**Interfaces:**
- Consumes: `film.STORY_SCHEMA`, `film._from_model`, `film.repair`, `film.validate`, `film.format_rules`, `film.slugify`, `shorts_playbook.ending_is_cliffhanger`.
- Produces:
  - `SERIAL_SCORES = ("hook", "secret", "twist", "cliffhanger", "characters", "stakes")`, `CRITIC_SCHEMA`.
  - `end_card(n: int, total: int, question: str) -> dict` → `{"end_label", "cta", "moral"}`; non-final `moral = f"{question} Part {n + 1}, tomorrow."`, final `moral = question` (the bible's ending line).
  - `part_prompt(bible: dict, n: int, previous: list[dict]) -> str`.
  - `normalize_part(data: dict, bible: dict, n: int, slug: str, tint: str, cast: dict | None) -> dict`: `film._from_model`, then (n > 1) replace `cast` with the season cast and remap unknown speaker ids by name, else narrator; set `name=f"{slug}-part-{n}"`, `title=bible["title"]`, `logline=bible["logline"]`, `series=f"PART {n} OF {total}"`, `end_card` fields, `freeze = n < total`, `grade="drama"`, `tint`, `audience="general"`, `serial={"season": slug, "part": n, "of": total, "genre": ...}`; return `film.repair(...)`.
  - `check_part(story: dict, n: int, total: int) -> list[str]`: `film.validate` errors, scene count 3-4, beat count 12-20, recap rule for n > 1, cliffhanger rule for n < total.
  - `write_season(genre: str, idea: str, cfg: dict, parts: int = PARTS_DEFAULT, room=None, ask=None, critic=None, root: Path = SERIALS, attempts: int = 3) -> Path` (returns the season dir). Flow: bible (retry with `check_bible` problems, `attempts` tries) → parts 1..N in order (each: draft, `check_part` problems fed back up to `attempts`, then critic and one punch-up when any score < 8, keep the first valid draft if the punch-up fails) → write `part-{n}.json` files and `season.json` **only after every part is valid** (write to `<slug>.tmp/` then rename). Raise on failure; nothing is left behind.
  - `SERIALS = DATA / "serials"`.

- [ ] **Step 1: Failing tests** (fake `room`, `ask`, `critic`; parts built from `clocktower-bo.json` reshaped like `tests/test_film_auto.model_draft`, trimmed to 3-4 scenes / 12-20 beats, with a cliffhanger last line and a "Last time ..." first line for n > 1):
  - `test_end_card_non_final` / `test_end_card_final`: exact strings from Global Constraints.
  - `test_normalize_part_forces_season_cast`: part 2 draft renames a character and changes its voice → result cast equals part 1 cast; speaker remapped.
  - `test_check_part_requires_recap` / `test_check_part_requires_cliffhanger` / `test_check_part_final_needs_no_cliffhanger`.
  - `test_write_season_writes_all_parts`: 4 parts on disk, `season.json` has `genre`, `tint`, `bible`, `parts[n].file`, no `video_id`; every part passes `film.validate`.
  - `test_write_season_feeds_back_problems`: first part draft lacks a cliffhanger → second `ask` prompt contains "cliffhanger".
  - `test_write_season_punch_up_on_low_score`: critic returns `twist: 5` once → one extra `ask` call containing "head writer".
  - `test_write_season_failure_leaves_nothing`: `ask` always returns an invalid part → raises, `root` has no season dir and no `.tmp` dir.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** `part_prompt` = season brief (craft rules from Task 3) + `film.format_rules({"seconds": "60-100", "scenes": "3 or 4", "beats": "12-20", "per_scene": "3-6"}, 4)` + the bible JSON + summaries of earlier parts (title of each scene + last line) + this part's plan entry + recap/cliffhanger rules + "write `moral` as an empty string, it is filled in by code".
- [ ] **Step 4: Run** → PASS. **Commit** `feat(serial): write and check season parts`.

### Task 5: State, metadata and `--next` posting

**Files:**
- Modify: `src/serial.py`
- Test: `tests/test_serial.py`

**Interfaces:**
- Produces:
  - `load_seasons(root=SERIALS) -> list[dict]` (sorted by `created`), `save_season(season: dict, root=SERIALS)` (atomic tmp+replace), `active_season(seasons) -> dict | None` (first with an unposted part).
  - `next_genre(seasons) -> str` (alternates from the newest season; `tech_mystery` when none), `next_tint(seasons) -> str` (cycles `TINTS` order, never equal to the newest), `next_idea(genre, seasons) -> str` (first unused in `IDEAS[genre]`, cycles).
  - `metadata(season: dict, story: dict, n: int, links: list[str]) -> dict`: keys `title, description, tags, seconds?, ai_disclosure, pinned_comment, serial`; title rule and hashtag rule from Global Constraints; description = logline, `Part 1: <url>` and previous part URL when known (from `links`), disclosure, hashtags line; `pinned_comment` = this part's bible `question` (non-final) or "Did you see the twist coming?" (final).
  - `post_next(cfg: dict, upload: bool, writer=write_season, producer=film.produce, uploader=None, root=SERIALS) -> dict | None`: one part per call as in the spec; records per part in `season.json` (`video_id`, `published_at`, `pending_upload`) and appends to `history["serials"]` a record `{video_id, date, title, topic: f"{season title} — Part {n}", episode: {series_id: slug, part: n, total_parts: N}, kind: "serial", genre}`; `uploader` defaults to `upload.upload_video` with `contains_synthetic_media: True`; thumbnail via `upload.set_thumbnail(id, meta["cover"])`, failure logged only. Without `upload`, it renders and writes metadata but records nothing.
  - CLI `main()`: `--next [--upload]`, `--write [--genre G] [--idea TEXT] [--parts N]`, `<slug> --part N [--stills] [--look world|flat]`, `--list`.

- [ ] **Step 1: Failing tests** (tmp `root`, patched `load_history`/`save_history`, fake producer returning `(Path("x.mp4"), {"cover": "c.jpg"})`, fake uploader returning ids):
  - `test_next_genre_alternates`, `test_next_tint_never_repeats`, `test_next_idea_skips_used`.
  - `test_title_format` ("| Part 2"), `test_title_final_part`, `test_title_trimmed_to_60` (long season title; suffix kept, cut on a word boundary), `test_hashtags_by_genre`, `test_description_links_part_one`.
  - `test_post_next_starts_season_when_none`: writer called with `genre="tech_mystery"`; part 1 uploaded; season.json part 1 has `video_id`; history `serials` has one record with `episode.part == 1`.
  - `test_post_next_one_part_per_call`: two calls → parts 1 and 2 posted, writer called once.
  - `test_post_next_no_new_season_mid_season`: active season with part 3 unposted → writer not called.
  - `test_post_next_pending_upload_raises`: part marked `pending_upload` → `RuntimeError`, uploader not called.
  - `test_post_next_after_finale_starts_drama`: finished tech_mystery season → writer called with `genre="drama"`.
  - `test_post_next_render_failure_retries_same_part`: producer raises once → next call renders the same part.
  - `test_post_next_preview_records_nothing`: `upload=False` → no `video_id`, no history change.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** Render via `producer(story, OUT / f"work_serial_{slug}_{n}", look="world")` (work dir per part), rewrite `out/film_<name>.json` meta with `metadata(...)` merged over film's `cover`/`levels`/`look`.
- [ ] **Step 4: Run** → PASS. **Commit** `feat(serial): season state, metadata and daily posting`.

### Task 6: Playlists, measurement, workflow and docs

**Files:**
- Modify: `src/playlists.py` (`main`), `src/performance.py` (~line 128), `.github/workflows/film.yml`, `CLAUDE.md`
- Create: `.claude/skills/techpop/sub-skills/serial.md`
- Test: `tests/test_playlists.py`, `tests/test_serial.py`

**Interfaces:**
- Consumes: `history["serials"]` records from Task 5.
- Produces: `common.published(history) -> list[dict]` = `history["videos"] + history.get("serials", [])`, used by `playlists.main` and the `performance.py` loop.

- [ ] **Step 1: Failing tests:** `test_playlist_title_for_serial` (record with topic "The Vanished Log — Part 2" and `episode.series_id` → "The Vanished Log: the full story | Tech Pop Daily"); `test_published_includes_serials` (in `tests/test_serial.py`).
- [ ] **Step 2: Run** → FAIL (published missing). **Step 3: Implement** `common.published`, use it in `playlists.main` and `performance.py`. Check `performance.py` and `analytics` only read fields serial records have (`video_id`, `date`, `topic`); add defaults where they read more.
- [ ] **Step 4: Workflow.** In `film.yml` render step: when `github.event.schedule == "7 13 * * *"` (or dispatch input `mode == serial`), run `python -m src.serial --next $up` instead of `src.film`; add a `mode` choice input (`tale`, `serial`, default `tale`); test step runs `test_film*.py` and `test_serial.py`; save step adds `data/serials`; artifact paths keep `out/film_*`. Update the header comment and the 13:07 cron comment ("daily 18:37 IST: next serial part").
- [ ] **Step 5: Docs.** CLAUDE.md: a "Serial stories (`src/serial.py`)" section (commands, state file, slot, rules) in the house style. `sub-skills/serial.md`: how to write/review/re-render a season, and route it from `.claude/skills/techpop/SKILL.md`.
- [ ] **Step 6: Run** `python -m unittest discover -s tests -v` → all PASS. **Commit** `feat(serial): playlists, measurement, daily workflow slot and docs`.

### Task 7: First real season

- [ ] **Step 1:** With `GEMINI_API_KEY` set, run `python -m src.serial --write --genre tech_mystery`; read the bible and all parts; confirm secret, 2+ twists with earlier setups, cliffhangers, recaps, invented names. Fix prompts if the model misses rules (then re-run the tests).
- [ ] **Step 2:** `python -m src.serial <slug> --part 1 --stills`, then a full render of part 1; watch it; check length 60-100 s spoken (< 175 s total), bars, tint, freeze + sting, end card.
- [ ] **Step 3:** Commit the season under `data/serials/` so the first scheduled run posts its part 1. Push to `main` (owner prefers end-to-end).
