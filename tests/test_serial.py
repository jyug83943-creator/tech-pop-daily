import copy
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import film, serial


def bible(parts=4):
    return {
        "title": "The Vanished Log", "genre": "tech_mystery", "logline": "A server log vanishes. So does its keeper.",
        "parts": parts,
        "secret": {"what": "Nia deleted the log to protect her brother", "who_knows": "Nia", "who_hides": "Nia",
                   "why": "her brother wrote the bug", "reveal_part": parts},
        "twists": [
            {"reveal": "The night guard is Nia's brother", "reveal_part": 2, "setup": "guard hums Nia's song", "setup_part": 1},
            {"reveal": "The log was copied before it was deleted", "reveal_part": 3, "setup": "a second blinking drive", "setup_part": 2},
        ],
        "characters": [
            {"name": "Nia", "species": "human", "want": "keep her job", "flaw": "lies to protect", "hides": "she deleted it",
             "voice_style": "clipped", "arc": ["guarded", "cornered", "cracking", "honest"][:parts]},
            {"name": "Bolt", "species": "robot", "want": "find the truth", "flaw": "trusts data only", "hides": "nothing",
             "voice_style": "flat", "arc": ["cold", "curious", "doubting", "loyal"][:parts]},
            {"name": "Rook", "species": "human", "want": "the guard job", "flaw": "silent", "hides": "he is Nia's brother",
             "voice_style": "slow", "arc": ["quiet", "nervous", "exposed", "grateful"][:parts]},
        ],
        "part_plan": [{"part": n, "events": f"part {n} events", "question": f"Who did it in part {n}?",
                       "cliffhanger": "" if n == parts else f"But the drive was still blinking in part {n}?",
                       "cliff_kind": "reveal", "answer_next": "" if n == parts else "it was a copy"}
                      for n in range(1, parts + 1)],
        "ending": "Nia tells the truth and saves her brother's job.",
    }


class BibleTests(unittest.TestCase):
    def test_check_bible_ok(self):
        self.assertEqual(serial.check_bible(bible()), [])

    def test_check_bible_twist_setup_after_reveal(self):
        b = bible()
        b["twists"][0]["setup_part"] = 3
        problems = serial.check_bible(b)
        self.assertEqual(len(problems), 1)
        self.assertIn("night guard", problems[0])

    def test_check_bible_fewer_than_two_twists(self):
        b = bible()
        b["twists"] = b["twists"][:1]
        self.assertTrue(any("twist" in p for p in serial.check_bible(b)))

    def test_check_bible_secret_revealed_too_early(self):
        b = bible()
        b["secret"]["reveal_part"] = 2
        self.assertTrue(any("secret" in p for p in serial.check_bible(b)))

    def test_check_bible_missing_cliffhanger(self):
        b = bible()
        b["part_plan"][1]["cliffhanger"] = ""
        self.assertTrue(any("cliffhanger" in p and "part 2" in p for p in serial.check_bible(b)))

    def test_check_bible_parts_out_of_range(self):
        b = bible()
        b["parts"] = 6
        self.assertTrue(any("parts" in p for p in serial.check_bible(b)))

    def test_check_bible_no_arc_change(self):
        b = bible()
        for c in b["characters"]:
            c["arc"] = ["same"] * 4
        self.assertTrue(any("arc" in p for p in serial.check_bible(b)))

    def test_check_bible_bad_genre(self):
        b = bible()
        b["genre"] = "romance"
        self.assertTrue(any("genre" in p for p in serial.check_bible(b)))

    def test_check_bible_plan_length_must_match_parts(self):
        b = bible()
        b["part_plan"] = b["part_plan"][:3]
        self.assertTrue(any("part_plan" in p for p in serial.check_bible(b)))

    def test_check_bible_needs_three_characters(self):
        b = bible()
        b["characters"] = b["characters"][:2]
        self.assertTrue(any("3-4 characters" in p for p in serial.check_bible(b)))

    def test_bible_prompt_mentions_rules(self):
        prompt = serial.bible_prompt("drama", "a stranger returns to the village", 4)
        for needle in ("drama", "a stranger returns to the village", "invented", "13+", "4 parts", "3-4 characters",
                       "robot or an animal"):
            self.assertIn(needle, prompt)

    def test_craft_demands_plain_spoken_words(self):
        self.assertIn("no technical jargon", serial.CRAFT)
        self.assertIn("12-year-old", serial.CRAFT)

    def test_ideas_per_genre(self):
        for genre in serial.GENRES:
            self.assertEqual(len(serial.IDEAS[genre]), 10)
            self.assertEqual(len(set(serial.IDEAS[genre])), 10)


def draft(n, total=4):
    """A model-shaped part (cast as a list with ids) built from a real story: 4 scenes, 16 beats."""
    s = copy.deepcopy(film.load_story(film.STORIES / "clocktower-bo.json"))
    s["cast"] = [dict(c, id=k) for k, c in s["cast"].items()]
    s["moral"] = ""
    if n > 1:
        s["scenes"][0]["beats"][0] = {"who": "narrator", "text": "Last time, the clock stopped and Bo hid the truth.",
                                      "emotion": "neutral"}
    last = s["scenes"][-1]["beats"]
    last[-1] = dict(last[-1], who="narrator", text="But who opened the tower door that night?" if n < total
                    else "And the clock never lied again.")
    return s


def no_cliffhanger(n, total=4):
    s = draft(n, total)
    s["scenes"][-1]["beats"][-1]["text"] = "They all went home and slept well."
    return s


class Room:
    """Fake Gemini: the bible, then queued part drafts (default: valid drafts in order), and recorded prompts."""

    def __init__(self, parts=None, scores=None):
        self.prompts, self.parts, self.scores, self.n = [], list(parts or []), list(scores or []), 0

    def room(self, prompt):
        return bible()

    def ask(self, prompt):
        self.prompts.append(prompt)
        if self.parts:
            return copy.deepcopy(self.parts.pop(0))
        return draft(int(re.search(r"Write part (\d+) of", prompt).group(1)))

    def critic(self, prompt):
        base = {k: 9 for k in serial.SERIAL_SCORES}
        return dict(base, **(self.scores.pop(0) if self.scores else {}), notes=["scene 2 beat 1: sharper line"])


class EndCardTests(unittest.TestCase):
    def test_end_card_non_final(self):
        self.assertEqual(serial.end_card(2, 4, "Who opened the vault?"),
                         {"end_label": "TO BE CONTINUED", "cta": "PART 3 TOMORROW · FOLLOW SO YOU DON'T MISS IT",
                          "moral": "Who opened the vault? Part 3, tomorrow."})

    def test_end_card_final(self):
        self.assertEqual(serial.end_card(4, 4, "Did you see the twist coming?"),
                         {"end_label": "THE END", "cta": "A NEW STORY STARTS TOMORROW",
                          "moral": "Did you see the twist coming?"})


class PartTests(unittest.TestCase):
    def setUp(self):
        self.part1 = serial.normalize_part(draft(1), bible(), 1, "the-vanished-log", "#3a5a9a", None)

    def test_normalize_sets_serial_fields(self):
        p = self.part1
        self.assertEqual(p["name"], "the-vanished-log-part-1")
        self.assertEqual(p["title"], "The Vanished Log")
        self.assertEqual(p["series"], "PART 1 OF 4")
        self.assertEqual(p["end_label"], "TO BE CONTINUED")
        self.assertEqual(p["moral"], "Who opened the tower door that night? Part 2, tomorrow.")
        self.assertTrue(p["freeze"])
        self.assertEqual((p["grade"], p["tint"]), ("drama", "#3a5a9a"))
        self.assertEqual(p["serial"], {"season": "the-vanished-log", "part": 1, "of": 4, "genre": "tech_mystery"})
        film.validate(p)

    def test_card_falls_back_to_plan_question_for_but_statement(self):
        d = draft(2)
        d["scenes"][-1]["beats"][-1]["text"] = "But someone had already copied the log."
        p = serial.normalize_part(d, bible(), 2, "s", "#3a5a9a", self.part1["cast"])
        self.assertEqual(p["moral"], "Who did it in part 2? Part 3, tomorrow.")

    def test_final_part_has_no_freeze(self):
        p = serial.normalize_part(draft(4), bible(), 4, "the-vanished-log", "#3a5a9a", self.part1["cast"])
        self.assertFalse(p["freeze"])
        self.assertEqual(p["end_label"], "THE END")

    def test_normalize_part_forces_season_cast(self):
        d = draft(2)
        bo = next(c for c in d["cast"] if c["id"] == "bo")
        bo.update(id="bobby", voice="am_liam", color="#000000")
        for sc in d["scenes"]:
            sc["stage"] = [dict(x, id="bobby") if x["id"] == "bo" else x for x in sc["stage"]]
            for b in sc["beats"]:
                if b["who"] == "bo":
                    b["who"] = "bobby"
                if isinstance(b.get("react"), dict) and "bo" in b["react"]:
                    b["react"]["bobby"] = b["react"].pop("bo")
                if isinstance(b.get("move"), dict) and "bo" in b["move"]:
                    b["move"]["bobby"] = b["move"].pop("bo")
        p = serial.normalize_part(d, bible(), 2, "the-vanished-log", "#3a5a9a", self.part1["cast"])
        self.assertEqual(p["cast"], self.part1["cast"])
        speakers = {b["who"] for sc in p["scenes"] for b in sc["beats"]}
        self.assertIn("bo", speakers)
        self.assertNotIn("bobby", speakers)
        film.validate(p)

    def test_check_part_ok(self):
        p = serial.normalize_part(draft(2), bible(), 2, "s", "#3a5a9a", self.part1["cast"])
        self.assertEqual(serial.check_part(p, 2, 4), [])

    def test_check_part_requires_recap(self):
        p = serial.normalize_part(draft(1), bible(), 2, "s", "#3a5a9a", self.part1["cast"])
        self.assertTrue(any("Last time" in x for x in serial.check_part(p, 2, 4)))

    def test_check_part_requires_cliffhanger(self):
        p = serial.normalize_part(no_cliffhanger(2), bible(), 2, "s", "#3a5a9a", self.part1["cast"])
        self.assertTrue(any("cliffhanger" in x for x in serial.check_part(p, 2, 4)))

    def test_check_part_final_needs_no_cliffhanger(self):
        p = serial.normalize_part(no_cliffhanger(4), bible(), 4, "s", "#3a5a9a", self.part1["cast"])
        self.assertEqual(serial.check_part(p, 4, 4), [])

    def test_normalize_strips_speaker_prefix(self):
        d = draft(2)
        d["scenes"][1]["beats"][0] = dict(d["scenes"][1]["beats"][0], who="bo", text="Bo: I broke it and I hid it.")
        d["scenes"][1]["beats"][1] = dict(d["scenes"][1]["beats"][1], who="narrator", text="Narrator: The gears went quiet.")
        p = serial.normalize_part(d, bible(), 2, "s", "#3a5a9a", self.part1["cast"])
        self.assertEqual(p["scenes"][1]["beats"][0]["text"], "I broke it and I hid it.")
        self.assertEqual(p["scenes"][1]["beats"][1]["text"], "The gears went quiet.")

    def test_normalize_drops_moves_into_taken_slots(self):
        d = draft(1)
        scene = d["scenes"][0]
        taken = {x["id"]: x["slot"] for x in scene["stage"]}
        mover, other = list(taken)[:2]
        scene["beats"][1] = dict(scene["beats"][1], move={mover: taken[other]})
        with self.assertRaises(ValueError):
            film.validate(film.repair(film._from_model(copy.deepcopy(d))))
        p = serial.normalize_part(d, bible(), 1, "s", "#3a5a9a", None)
        film.validate(p)
        self.assertNotIn(mover, (p["scenes"][0]["beats"][1].get("move") or {}))

    def test_normalize_uppercases_scene_labels(self):
        d = draft(1)
        d["scenes"][0]["label"] = "ControlRoom"
        p = serial.normalize_part(d, bible(), 1, "s", "#3a5a9a", None)
        self.assertEqual(p["scenes"][0]["label"], "CONTROLROOM")

    def test_check_part_rejects_narrator_statement_with_question_mark(self):
        d = draft(2)
        d["scenes"][-1]["beats"][-1]["text"] = "The heavy steel door slams shut and locks itself automatically?"
        p = serial.normalize_part(d, bible(), 2, "s", "#3a5a9a", self.part1["cast"])
        self.assertTrue(any("cliffhanger" in x for x in serial.check_part(p, 2, 4)))

    def test_check_part_accepts_spoken_question_and_but_turn(self):
        for who, text in (("narrator", "But someone had already copied the log."),
                          ("bo", "You were in the tower all night?"),
                          ("narrator", "So who left the door open?")):
            d = draft(2)
            d["scenes"][-1]["beats"][-1] = dict(d["scenes"][-1]["beats"][-1], who=who, text=text)
            p = serial.normalize_part(d, bible(), 2, "s", "#3a5a9a", self.part1["cast"])
            self.assertEqual(serial.check_part(p, 2, 4), [], text)

    def test_part_prompt_quotes_previous_last_line_for_recap(self):
        prev = serial.normalize_part(draft(1), bible(), 1, "s", "#3a5a9a", None)
        prompt = serial.part_prompt(bible(), 2, [prev])
        self.assertIn('Part 1 ended on: "But who opened the tower door that night?"', prompt)

    def test_check_part_beat_count(self):
        d = draft(1)
        d["scenes"][0]["beats"] = d["scenes"][0]["beats"][:1]
        d["scenes"][1]["beats"] = d["scenes"][1]["beats"][:1]
        p = serial.normalize_part(d, bible(), 1, "s", "#3a5a9a", None)
        self.assertTrue(any("beats" in x for x in serial.check_part(p, 1, 4)))


class WriteSeasonTests(unittest.TestCase):
    def write(self, fake, root):
        return serial.write_season("tech_mystery", "a vanished log", {}, root=root, room=fake.room, ask=fake.ask,
                                   critic=fake.critic, tint="#b07a30")

    def test_write_season_writes_all_parts(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self.write(Room(), Path(tmp))
            season = json.loads((folder / "season.json").read_text(encoding="utf-8"))
            self.assertEqual((season["genre"], season["tint"], season["slug"]), ("tech_mystery", "#b07a30", "the-vanished-log"))
            self.assertEqual(season["bible"]["title"], "The Vanished Log")
            self.assertEqual([p["n"] for p in season["parts"]], [1, 2, 3, 4])
            for entry in season["parts"]:
                self.assertNotIn("video_id", entry)
                story = json.loads((folder / entry["file"]).read_text(encoding="utf-8"))
                film.validate(story)
                self.assertEqual(story["serial"]["part"], entry["n"])

    def test_write_season_feeds_back_problems(self):
        fake = Room(parts=[no_cliffhanger(1)])
        with tempfile.TemporaryDirectory() as tmp:
            self.write(fake, Path(tmp))
        self.assertIn("cliffhanger", fake.prompts[1])
        self.assertIn("problems", fake.prompts[1])

    def test_write_season_punch_up_on_low_score(self):
        fake = Room(scores=[{"twist": 5}])
        with tempfile.TemporaryDirectory() as tmp:
            self.write(fake, Path(tmp))
        self.assertEqual(len(fake.prompts), 5)
        self.assertIn("head writer", fake.prompts[1])

    def test_write_season_failure_leaves_nothing(self):
        fake = Room(parts=[no_cliffhanger(1)] * 20)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                self.write(fake, Path(tmp))
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_write_season_punch_up_error_keeps_first_draft(self):
        fake = Room(scores=[{"twist": 5}])
        calls = {"n": 0}
        real_ask = fake.ask

        def ask(prompt):
            if "head writer" in prompt:
                raise RuntimeError("Gemini failed: gemini-x: HTTP 429")
            calls["n"] += 1
            return real_ask(prompt)
        with tempfile.TemporaryDirectory() as tmp:
            folder = serial.write_season("tech_mystery", "x", {}, root=Path(tmp), room=fake.room, ask=ask,
                                         critic=fake.critic)
            self.assertTrue((folder / "part-4.json").exists())
        self.assertEqual(calls["n"], 4)

    def test_patient_retries_quota_errors(self):
        waits, replies = [], [RuntimeError("Gemini failed: m: HTTP 429"), RuntimeError("Gemini failed: m: HTTP 429"), {"ok": 1}]

        def call(prompt):
            reply = replies.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return reply
        self.assertEqual(serial._patient(call, sleep=waits.append)("p"), {"ok": 1})
        self.assertEqual(waits, list(serial.QUOTA_WAITS[:2]))

    def test_patient_retries_when_last_model_is_missing(self):
        # every model rate limited, the last fallback missing: script_gen reports the missing model
        replies = [RuntimeError("Gemini failed: gemini-2.5-flash-lite: model not available"), {"ok": 1}]

        def call(prompt):
            reply = replies.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return reply
        waits = []
        self.assertEqual(serial._patient(call, sleep=waits.append)("p"), {"ok": 1})
        self.assertEqual(waits, [serial.QUOTA_WAITS[0]])

    def test_part_prompt_states_exact_cliffhanger_rule(self):
        prompt = serial.part_prompt(bible(), 2, [serial.normalize_part(draft(1), bible(), 1, "s", "#3a5a9a", None)])
        self.assertIn("ends with a question mark", prompt)
        self.assertIn("12-20 beats", prompt)

    def test_patient_gives_up_and_passes_other_errors(self):
        def quota(prompt):
            raise RuntimeError("Gemini failed: m: HTTP 429")

        def broken(prompt):
            raise RuntimeError("Gemini failed: m: HTTP 400 bad schema")
        waits = []
        with self.assertRaises(RuntimeError):
            serial._patient(quota, sleep=waits.append)("p")
        self.assertEqual(waits, list(serial.QUOTA_WAITS))
        waits.clear()
        with self.assertRaises(RuntimeError):
            serial._patient(broken, sleep=waits.append)("p")
        self.assertEqual(waits, [])

    def test_bible_retry_feeds_back_problems(self):
        prompts, bad = [], bible()
        bad["twists"] = bad["twists"][:1]
        replies = [bad, bible()]

        def room(prompt):
            prompts.append(prompt)
            return copy.deepcopy(replies.pop(0))
        fake = Room()
        with tempfile.TemporaryDirectory() as tmp:
            serial.write_season("tech_mystery", "x", {}, root=Path(tmp), room=room, ask=fake.ask, critic=fake.critic)
        self.assertIn("at least 2 twists", prompts[1])


def season_stub(created, genre="tech_mystery", tint="#3a5a9a", idea="x", posted=(), parts=4, slug=None):
    return {"slug": slug or f"s-{created}", "title": "The Vanished Log", "genre": genre, "tint": tint, "idea": idea,
            "created": created, "bible": bible(parts),
            "parts": [dict({"n": n, "file": f"part-{n}.json"}, **({"video_id": f"v{n}"} if n in posted else {}))
                      for n in range(1, parts + 1)]}


class RotationTests(unittest.TestCase):
    def test_next_genre_alternates(self):
        self.assertEqual(serial.next_genre([]), "tech_mystery")
        self.assertEqual(serial.next_genre([season_stub("1")]), "drama")
        self.assertEqual(serial.next_genre([season_stub("1"), season_stub("2", genre="drama")]), "tech_mystery")

    def test_next_tint_never_repeats(self):
        seasons = []
        for i in range(6):
            tint = serial.next_tint(seasons)
            self.assertIn(tint, serial.TINTS.values())
            if seasons:
                self.assertNotEqual(tint, seasons[-1]["tint"])
            seasons.append(season_stub(str(i), tint=tint))

    def test_next_idea_skips_used(self):
        used = [season_stub("1", idea=serial.IDEAS["drama"][0], genre="drama")]
        self.assertEqual(serial.next_idea("drama", used), serial.IDEAS["drama"][1])
        self.assertEqual(serial.next_idea("tech_mystery", used), serial.IDEAS["tech_mystery"][0])

    def test_active_season_is_first_unfinished(self):
        done, live = season_stub("1", posted=(1, 2, 3, 4)), season_stub("2", posted=(1,))
        self.assertIs(serial.active_season([done, live]), live)
        self.assertIsNone(serial.active_season([done]))


class MetadataTests(unittest.TestCase):
    def meta(self, n, title="The Vanished Log", genre="tech_mystery", links=()):
        season = season_stub("1", genre=genre)
        season["title"] = title
        story = {"logline": "A server log vanishes.", "theme": "tech mystery"}
        return serial.metadata(season, story, n, list(links))

    def test_title_format(self):
        self.assertEqual(self.meta(2)["title"], "The Vanished Log | Part 2")

    def test_title_final_part(self):
        self.assertEqual(self.meta(4)["title"], "The Vanished Log | Final Part")

    def test_title_trimmed_to_60(self):
        full = "The Extremely Long Night When Every Server In Brightvale Went Dark"
        title = self.meta(4, title=full)["title"]
        self.assertLessEqual(len(title), 60)
        self.assertTrue(title.endswith(" | Final Part"))
        kept = title[:-len(" | Final Part")]
        self.assertTrue(full.startswith(kept))
        self.assertEqual(full[len(kept)], " ")  # cut on a word boundary

    def test_hashtags_by_genre(self):
        self.assertTrue(self.meta(1)["description"].rstrip().endswith("#shorts #mystery #techpoptales"))
        self.assertTrue(self.meta(1, genre="drama")["description"].rstrip().endswith("#shorts #story #techpoptales"))

    def test_description_links_part_one(self):
        d = self.meta(3, links=["https://youtu.be/v1", "https://youtu.be/v2"])["description"]
        self.assertIn("Part 1: https://youtu.be/v1", d)
        self.assertIn("Previous part: https://youtu.be/v2", d)
        self.assertIn(film.DISCLOSURE, d)

    def test_pinned_comment_is_part_question(self):
        self.assertEqual(self.meta(2)["pinned_comment"], "Who did it in part 2?")
        self.assertEqual(self.meta(4)["pinned_comment"], serial.FINAL_QUESTION)

    def test_pinned_comment_uses_written_cliffhanger(self):
        season = season_stub("1")
        story = {"logline": "x", "scenes": [{"beats": [{"who": "narrator", "text": "So who left the door open?"}]}]}
        self.assertEqual(serial.metadata(season, story, 2, [])["pinned_comment"], "Who left the door open?")


class PostNextTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "serials"
        self.history = {"videos": []}
        self.uploads, self.writes, self.renders = [], [], []
        self.fail_render = 0
        patches = [patch.object(serial, "load_history", lambda: self.history),
                   patch.object(serial, "save_history", lambda h: None)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def writer(self, genre, idea, cfg, root, tint):
        self.writes.append(genre)
        fake = Room()
        b = bible()
        b["title"] = f"Season {len(self.writes)}"
        fake.room = lambda prompt: copy.deepcopy(b)
        return serial.write_season(genre, idea, cfg, root=root, room=fake.room, ask=fake.ask, critic=fake.critic, tint=tint)

    def producer(self, story, work, look="world"):
        if self.fail_render:
            self.fail_render -= 1
            raise RuntimeError("render failed")
        self.assertTrue(Path(work).is_dir(), "the render work folder must exist before film.produce runs")
        self.assertTrue(str(work).startswith(self.tmp.name))
        self.renders.append(story["name"])
        out = Path(self.tmp.name) / f"{story['name']}.mp4"
        out.write_bytes(b"mp4")
        return out, {"cover": "c.jpg", "seconds": 80.0}

    def uploader(self, path, meta, cfg):
        self.assertTrue(cfg["upload"]["contains_synthetic_media"])
        self.uploads.append(meta["title"])
        return f"vid{len(self.uploads)}"

    def post(self, upload=True):
        return serial.post_next({"upload": {}}, upload, writer=self.writer, producer=self.producer,
                                uploader=self.uploader, root=self.root, work_root=Path(self.tmp.name) / "out")

    def season(self, slug="season-1"):
        return json.loads((self.root / slug / "season.json").read_text(encoding="utf-8"))

    def test_post_next_starts_season_when_none(self):
        self.post()
        self.assertEqual(self.writes, ["tech_mystery"])
        self.assertEqual(self.uploads, ["Season 1 | Part 1"])
        self.assertEqual(self.season()["parts"][0]["video_id"], "vid1")
        self.assertEqual(len(self.history["serials"]), 1)
        rec = self.history["serials"][0]
        self.assertEqual(rec["episode"], {"series_id": "season-1", "part": 1, "total_parts": 4})
        self.assertEqual((rec["video_id"], rec["kind"], rec["genre"]), ("vid1", "serial", "tech_mystery"))
        self.assertEqual(rec["topic"], "Season 1 — Part 1")

    def test_post_next_one_part_per_call(self):
        self.post()
        self.post()
        self.assertEqual(self.writes, ["tech_mystery"])
        self.assertEqual(self.uploads, ["Season 1 | Part 1", "Season 1 | Part 2"])

    def test_post_next_no_new_season_mid_season(self):
        for _ in range(3):
            self.post()
        self.assertEqual(len(self.writes), 1)
        self.assertNotIn("video_id", self.season()["parts"][3])

    def test_post_next_pending_upload_raises(self):
        self.post()
        season = self.season()
        season["parts"][1]["pending_upload"] = True
        serial.save_season(season, self.root)
        with self.assertRaises(RuntimeError):
            self.post()
        self.assertEqual(len(self.uploads), 1)

    def test_post_next_after_finale_starts_drama(self):
        for _ in range(5):
            self.post()
        self.assertEqual(self.writes, ["tech_mystery", "drama"])
        self.assertEqual(self.uploads[-1], "Season 2 | Part 1")
        self.assertNotEqual(self.season("season-2")["tint"], self.season("season-1")["tint"])

    def test_post_next_render_failure_retries_same_part(self):
        self.post()
        self.fail_render = 1
        with self.assertRaises(RuntimeError):
            self.post()
        self.post()
        self.assertEqual(self.uploads, ["Season 1 | Part 1", "Season 1 | Part 2"])

    def test_post_next_preview_records_nothing(self):
        result = self.post(upload=False)
        self.assertEqual(self.uploads, [])
        self.assertNotIn("video_id", self.season()["parts"][0])
        self.assertNotIn("serials", self.history)
        self.assertEqual(result["part"], 1)
        meta = json.loads(Path(result["output"]).with_suffix(".json").read_text(encoding="utf-8"))["meta"]
        self.assertEqual(meta["title"], "Season 1 | Part 1")

    def test_part_two_description_links_part_one(self):
        self.post()
        result = self.post(upload=False)
        meta = json.loads(Path(result["output"]).with_suffix(".json").read_text(encoding="utf-8"))["meta"]
        self.assertIn("Part 1: https://youtu.be/vid1", meta["description"])


class PublishedTests(unittest.TestCase):
    def test_published_includes_serials(self):
        from src import common
        hist = {"videos": [{"video_id": "a"}], "serials": [{"video_id": "b", "kind": "serial"}]}
        self.assertEqual([v["video_id"] for v in common.published(hist)], ["a", "b"])
        self.assertEqual([v["video_id"] for v in common.published({"videos": [{"video_id": "a"}]})], ["a"])

    def test_analytics_knows_serial_publish_dates(self):
        from src import analytics
        hist = {"videos": [{"video_id": "a", "date": "2026-11-01"}], "serials": [{"video_id": "b", "date": "2026-11-30"}]}
        self.assertEqual(analytics.published_dates(hist), {"a": "2026-11-01", "b": "2026-11-30"})


if __name__ == "__main__":
    unittest.main()
