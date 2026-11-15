import copy
import datetime as dt
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import film, film_cast, film_teasers


def scene(label, a, ends):
    return {"label": label, "a": a, "b": ends[-1], "ends": ends}


class TeaserWindowTests(unittest.TestCase):
    def test_hook_and_peak_never_spoil_the_ending(self):
        scenes = [scene("THE HOOK", 3, [8, 14, 20]), scene("ONCE UPON A TIME", 20, [27, 34, 41, 50, 62]),
                  scene("THE PLAN", 62, [70, 80]), scene("THE TWIST", 80, [90, 100, 112]),
                  scene("THE FIX", 112, [120, 130]), scene("HAPPILY EVER AFTER", 130, [140])]
        wins = film_teasers.pick_windows(scenes)
        self.assertEqual(wins[0][0], "hook")
        self.assertEqual(wins[0][1], 0.0)
        self.assertLessEqual(wins[0][2] + film_teasers.CARD, film_teasers.MAX_TEASER)
        self.assertEqual(wins[1][0], "The Twist")
        self.assertEqual(wins[1][1], 80)
        self.assertEqual(wins[1][2], 112)  # stops before THE FIX

    def test_too_short_windows_are_dropped(self):
        scenes = [scene("THE HOOK", 0, [5]), scene("THE FIX", 5, [9])]
        self.assertEqual(film_teasers.pick_windows(scenes), [])

    def test_timeline_reads_spec_frames(self):
        spec = {"fps": 30, "scenes": [{"label": "X", "a": 30, "b": 300, "beats": [{"b": 150}, {"b": 300}]}]}
        self.assertEqual(film_teasers.timeline(spec), [{"label": "X", "a": 1.0, "b": 10.0, "ends": [5.0, 10.0]}])

    def test_slots_start_tomorrow_one_per_day(self):
        slots = film_teasers.publish_slots(2, dt.date(2026, 11, 15))
        self.assertEqual([s.strftime("%Y-%m-%dT%H:%M") for s in slots], ["2026-11-16T09:30", "2026-11-17T09:30"])

    def test_metadata_links_the_episode(self):
        story = {"title": "Honey Tower", "logline": "A bear refuses spares.", "moral": "Keep a spare."}
        meta = film_teasers.metadata(story, {"label": "The Twist"}, "abc123", 2, "AI.")
        self.assertIn("https://youtu.be/abc123", meta["description"])
        self.assertIn("abc123", meta["pinned_comment"])
        self.assertEqual(meta["title"], "Honey Tower | The Twist")

    def test_upload_all_skips_done_and_records_ids(self):
        rec = {"film_id": "F", "teasers": [{"label": "hook", "id": "T1"}]}
        teasers = [{"label": "hook", "path": "a.mp4"}, {"label": "The Twist", "path": "b.mp4"}]
        story = {"title": "T", "logline": "L", "moral": "M"}
        saves = []
        with patch("src.upload.upload_video", return_value="T2") as up:
            film_teasers.upload_all(story, teasers, rec, {}, "AI.", lambda: saves.append(1))
        self.assertEqual(up.call_count, 1)
        self.assertEqual(rec["teasers"][1]["id"], "T2")
        self.assertNotIn("pending", rec["teasers"][1])
        self.assertTrue(up.call_args[0][1]["publish_at"].endswith("Z"))


class CastBookTests(unittest.TestCase):
    def story(self):
        return copy.deepcopy(film.load_story(film.STORIES / "clocktower-bo.json"))

    def test_remember_then_apply_restores_the_look(self):
        s = self.story()
        cid, c = next(iter(s["cast"].items()))
        book = film_cast.remember(s, {"characters": [{"name": c["name"], "catchphrase": "Tick tock!"}]}, {}, "2026-11-15")
        row = book[c["name"].lower()]
        self.assertEqual(row["catchphrase"], "Tick tock!")
        self.assertEqual(row["episodes"], [s["name"]])
        changed = self.story()
        changed["cast"][cid]["color"] = "#000000"
        changed["cast"][cid]["voice"] = "zz"
        self.assertIn(c["name"], film_cast.apply(changed, book))
        self.assertEqual(changed["cast"][cid]["color"], c["color"])
        self.assertEqual(changed["cast"][cid]["voice"], c["voice"])

    def test_regulars_prefer_fewest_episodes(self):
        book = {"a": {"name": "A", "episodes": ["x", "y"]}, "b": {"name": "B", "episodes": ["x"]}}
        self.assertEqual([r["name"] for r in film_cast.regulars(book, 1)], ["B"])
        self.assertIn("RETURNING CAST", film_cast.brief(film_cast.regulars(book)))
        self.assertEqual(film_cast.brief([]), "")

    def test_book_round_trip(self):
        p = Path(tempfile.mkdtemp()) / "cast.json"
        film_cast.save({"a": {"name": "A"}}, p)
        self.assertEqual(film_cast.load(p), {"a": {"name": "A"}})

    def test_generate_offers_regulars_to_the_writer(self):
        s = self.story()
        book = film_cast.remember(s, None, {}, "2026-11-15")
        draft = copy.deepcopy(s)
        draft["cast"] = [dict(c, id=k) for k, c in draft["cast"].items()]
        prompts = []

        def ask(p):
            prompts.append(p)
            return copy.deepcopy(draft)
        with patch.object(film, "GENERATED", Path(tempfile.mkdtemp())):
            film.generate_story("x", {}, ask=ask, cast_book=book)
        self.assertIn("RETURNING CAST", prompts[0])


if __name__ == "__main__":
    unittest.main()
