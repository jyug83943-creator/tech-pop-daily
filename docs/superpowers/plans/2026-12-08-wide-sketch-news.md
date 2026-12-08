# Wide Sketch News Videos Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `python -m src.film <story>` renders a 1920x1080 Hinglish sketch video, and the first one is an IPL 2027 auction preview.

**Architecture:** A new `sketch` look beside `world`, `flat` and `explainer`. It has its own 16:9 page and drawing files, reuses the characters and acting in `film/stage.js`, and draws one animated diagram ("board") per scene next to a host. Python validates the board data and times each item to the narration.

**Tech Stack:** Python (`src/film.py`, `unittest`), canvas 2D in headless Chromium, Edge TTS with Kokoro fallback, ffmpeg.

**Spec:** `docs/superpowers/specs/2026-12-08-wide-sketch-news-design.md`

## Global Constraints

- Sketch output is 1920x1080, 30 fps, 6-8 minutes. All other looks stay 1080x1920 and pixel-identical.
- Hinglish: Hindi in Devanagari, English names in Latin. Voice `hi-IN-MadhurNeural`, fallback Kokoro `hm_omega`.
- Explainer format: narrator only, `sources` required, stored in `assets/explainers/`, never in `--next` / `--all`.
- Predictions and targets carry the tag `SPECULATION`. No logos, official photos, match footage, quotes, betting or fantasy tips, financial advice.
- AI disclosure stays on. No upload until the owner has watched the preview and said yes.
- Work on local branch `wide-sketch-news`. Commit per task. Do not push.

## Review Focus

1. Long Devanagari captions or labels: wrap to at most 2 caption lines inside the frame, never clipped (Task 3).
2. Edge voice unreachable: the whole film uses Kokoro, never a mix of two voices (Task 4).
3. A table with 8 rows or an XI of 12 names: stays above the caption area (Task 3).
4. A sketch story with `--upload` or `length: "long"`: never cuts vertical teasers from a 16:9 film (Task 1).
5. A stat read before the auction and shown after it: every table and bar board states its "as of" date (Task 2).

---

### Task 1: The `sketch` look and its frame size

**Files:**
- Modify: `src/film.py` (`LOOKS`, `engine_sources`, `prepare_web`, `stills`, `produce`, `main`)
- Modify: `assets/cartoon-kit/film/stage.js:7-8` and every literal `540` in `placeOf` / `actorStates`
- Create: `assets/cartoon-kit/film/sketch.html`, `assets/cartoon-kit/film/sketch.js`, `assets/cartoon-kit/film/boards.js`
- Test: `tests/test_film_sketch.py`

**Interfaces:**
- Produces: `film.frame_size(look: str) -> tuple[int, int]`; `stage.js` `setStage({W, H, GY, SCALE, SLOT})` with those names exported as `let`.

- [ ] **Step 1:** Create the branch. Before editing, save a baseline: `python -m src.film xerox-parc-what-if --stills`, copy `out/work_film_xerox-parc-what-if/film_stills/` to the scratchpad.
- [ ] **Step 2: Write the failing test**

```python
class SketchLookTests(unittest.TestCase):
    def test_sketch_is_wide_and_the_rest_stay_vertical(self):
        self.assertEqual(film.frame_size("sketch"), (1920, 1080))
        for look in ("world", "flat", "explainer"):
            self.assertEqual(film.frame_size(look), (1080, 1920))

    def test_sketch_engine_files_exist(self):
        names = {name for src, name in film.engine_sources("sketch") if src.exists()}
        self.assertLessEqual({"index.html", "main.js", "boards.js", "stage.js", "motion.js"}, names)

    def test_a_wide_film_never_makes_vertical_teasers(self):
        self.assertFalse(film.wants_teasers({"length": "long"}, "sketch"))
        self.assertTrue(film.wants_teasers({"length": "long"}, "world"))
```

- [ ] **Step 3:** Run `python -m unittest tests.test_film_sketch -v`. Expected: FAIL, no attribute `frame_size`.
- [ ] **Step 4:** Implement `frame_size`, `wants_teasers(story: dict, look: str) -> bool`, and the `sketch` entries in `engine_sources` (`sketch.html` served as `index.html`, `sketch.js` as `main.js`). `look == "sketch"` implies `long_form`. `stills` uses 480x270 cells for wide looks. `prepare_web` also copies `NotoSansDevanagari-Bold.ttf`.
- [ ] **Step 5:** In `stage.js` add `setStage` and replace the literal `540` mid-line tests with `W / 2`. `sketch.js` calls it with `W 1920, H 1080, GY 1010, SCALE 0.72, SLOT {farleft: 230, left: 400, center: 960, right: 1520, farright: 1690}` and draws paper, host and nothing else yet. When `spec.host` is set, narrator beats animate that character.
- [ ] **Step 6:** Run the test. Expected: PASS. Re-run the xerox stills and compare each JPEG byte for byte with the baseline. Expected: identical.
- [ ] **Step 7:** Commit `Add a 16:9 sketch look to the film engine`.

### Task 2: Board data, validation and timing

**Files:**
- Modify: `src/film.py` (`validate`, `build_timeline`)
- Test: `tests/test_film_sketch.py`

**Interfaces:**
- Produces: scene field `board = {"type", "title", "as_of"?, "items": [...], "columns"?, "unit"?}` and beat field `show: int` (items visible by the end of that beat). The spec scene carries `board["at"]: list[int]`, one absolute frame per item. Story fields `host: str`, `lang: "hi" | "en"` are copied to the spec.

| type | items | item shape |
|---|---|---|
| `flow` | 2-5 | `{label}` |
| `compare` | 2 | `{label, points: [up to 3]}` |
| `timeline` | 2-6 | `{when, label}` |
| `table` | 1-8 rows | `{cells: [...]}` matching 2-4 `columns` |
| `bars` | 2-8 | `{label, value: number}` |
| `lineup` | 11-12 | `{label, role?}` |

`title` is at most 50 characters; `label`, `when`, `role`, each point and cell at most 28. `table` and `bars` require `as_of`.

- [ ] **Step 1: Write failing tests** using a three-scene sketch fixture built in the test file:
  - `test_bad_boards_are_rejected`: unknown type, 13-name lineup, 29-character label, table without `as_of`, row with the wrong cell count. Each message names the scene and the field.
  - `test_items_follow_the_narration`: `at` has one frame per item, non-decreasing, inside `[scene a, scene b)`; with `show: 1` on beat 1 and `show: 3` on beat 2, item 1 appears during beat 1 and items 2 and 3 during beat 2.
  - `test_items_spread_evenly_without_show`.
  - `test_host_must_be_in_the_cast`.
- [ ] **Step 2:** Run `python -m unittest tests.test_film_sketch -v`. Expected: the four new tests FAIL.
- [ ] **Step 3:** Implement `_board_errors(board: dict, where: str) -> list[str]` and `_board_times(board: dict, beats: list, a: int, b: int) -> list[int]` in `src/film.py`.
- [ ] **Step 4:** Run the tests. Expected: PASS.
- [ ] **Step 5:** Commit `Validate and time sketch boards`.

### Task 3: Draw the boards, captions and cards

**Files:**
- Modify: `assets/cartoon-kit/film/sketch.js`, `assets/cartoon-kit/film/boards.js`, `assets/cartoon-kit/film/sketch.html`
- Create: `assets/explainers/sketch-demo.json` (invented data, titled as a demo, one scene per board type, Hinglish, longest allowed labels)

**Interfaces:**
- Consumes: spec fields from Task 2.
- Produces: `boards.js` `drawBoard(g, board, f, box)` where `box = {x, y, w, h}`.

- [ ] **Step 1:** `boards.js`: one function per type. Ink strokes wobble from a seeded `rnd` (frame-pure) and draw themselves on over 12 frames from `board.at[i]`; labels fade in after their stroke. Font stack `FilmBold, FilmHindi`. Text shrinks to fit its cell.
- [ ] **Step 2:** `sketch.js`: paper background, board box `x 560, y 150, w 1300, h 690`, host on the other side, title card, chapter chip, two-line captions at `y >= 870`, `stat` and `verdict` cards, `tag` chip, answer card, progress bar.
- [ ] **Step 3:** Run `python -m src.film sketch-demo --stills`. Open the contact sheet and every full still.
  Expected: 1920x1080; no clipped or overlapping text; tables and the XI stay above captions; Devanagari renders with no empty boxes.
- [ ] **Step 4:** Fix and repeat Step 3 until it passes. Run the full suite: `python -m unittest discover -s tests -v`.
- [ ] **Step 5:** Commit `Draw sketch boards, captions and cards`.

### Task 4: Hinglish voice and metadata

**Files:**
- Modify: `src/film.py` (`speak`, `record_voices`, `_signature`, `_ending_line`, `explainer_metadata`, `upload_film`)
- Test: `tests/test_film_sketch.py`

**Interfaces:**
- Produces: `film.hindi_engine() -> str` (`"edge"` or `"kokoro"`, chosen once per recording run); `speak(text, who, story, work, tag, engine=None)`; optional story fields `tags: list[str]`, `hashtags: str`.

- [ ] **Step 1: Write failing tests** (patch `tts._edge_one` and `upload.upload_video`; no network):
  - `test_signature_changes_with_language`
  - `test_edge_failure_uses_one_voice_for_the_whole_film`: Edge fails on the third line, and every returned clip comes from the Kokoro stub.
  - `test_hindi_ending_is_hindi`: `_ending_line` starts with `तो जवाब ये है।`
  - `test_story_tags_replace_tech_history_tags`: description ends with the story's `hashtags`, not `#techhistory`.
  - `test_hindi_upload_is_marked_hi`: `cfg["upload"]["language"] == "hi"` and `contains_synthetic_media` is `True`.
- [ ] **Step 2:** Run them. Expected: FAIL.
- [ ] **Step 3:** Implement. An Edge failure mid-run restarts the recording with Kokoro. Convert Edge MP3 to WAV with ffmpeg as `tts._edge_sentences` does.
- [ ] **Step 4:** Run `python -m unittest discover -s tests -v`. Expected: PASS.
- [ ] **Step 5:** Commit `Hinglish narration and topic metadata for sketch films`.

### Task 5: First video, IPL 2027 auction preview

**Files:**
- Create: `assets/explainers/ipl-2027-auction-preview.json`
- Modify: `CLAUDE.md` (add the `sketch` look under "Offline tools"; correct the claim that cartoon films are 16:9)

- [ ] **Step 1:** Research from iplt20.com and BCCI first, then established outlets. Record auction date and venue, each team's purse and open slots, retained and released players, and the stats to be shown. A number seen on only a fan or aggregator site is not used.
- [ ] **Step 2:** Write 7-9 scenes, 800-1100 spoken words: hook; auction basics; purse (`bars`); biggest releases (`table`); needs of selected teams (`compare`); likely targets (`SPECULATION`); one predicted XI (`lineup`, `SPECULATION`); what to watch; answer plus comment question.
- [ ] **Step 3:** Run `python -m src.film ipl-2027-auction-preview --stills`. Check every on-screen number against its source.
- [ ] **Step 4:** Run `python -m src.film ipl-2027-auction-preview`. Expected: `out/film_ipl-2027-auction-preview.mp4`, 1920x1080 (`ffprobe`), 360-480 s. Watch sampled frames at every scene.
- [ ] **Step 5:** Commit. Give the owner the MP4 and sources. Stop: no upload without their yes. The video must go out before 16 December 2026.

### Task 6: Life stories, skill, workflow and commands

Added 2026-12-08 from the owner's message "make life stories animations skills workflows and commands".

**Files:**
- Create: `.claude/skills/techpop/sub-skills/sketch.md` (commands; recipes for news, IPL auction and life-story videos; the source rules from the spec)
- Modify: `.claude/skills/techpop/SKILL.md` (route to it)
- Create: `.github/workflows/sketch.yml` (manual run only: story name in, MP4 and JSON out as an artifact; no upload step)
- Test: `tests/test_film_sketch.py` `test_the_workflow_never_uploads` (file exists, has `workflow_dispatch`, has no `schedule:` and no `--upload`)

- [ ] **Step 1:** Write the failing test, run it, see FAIL.
- [ ] **Step 2:** Write the workflow (copy the setup steps of `.github/workflows/film.yml`), the sub-skill and the route.
- [ ] **Step 3:** Run the full suite. Expected: PASS. Commit `Add the sketch video skill and render workflow`.

**Task 6 addition (owner, 2026-12-08: "get niches", "cover all domains", keep what gets views; explain money, finance and systems):**
- Create `assets/sketch_niches.json`: domains `tech_news`, `ipl`, `money_explained`, `systems_explained`, `life_stories`, each with 5+ starter topics, angle and source rules.
- Add `src/sketch_plan.py`: `next_niche(history) -> str` rotates through every domain until each has 2 measured videos, then weights by measured views (`learn.weights(history, "niche")`). `python -m src.sketch_plan` prints the next 4 topics.
- Tests: `test_every_domain_gets_tried_first`, `test_winning_domain_gets_more_slots`.
