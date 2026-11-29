import copy
import tempfile
import unittest
from pathlib import Path

import numpy as np

from src import film


def base_story():
    return copy.deepcopy(film.load_story(film.STORIES / "clocktower-bo.json"))


def voices_for(story):
    keys = ["title", "moral"] + [f"s{i}b{j}" for i, s in enumerate(story["scenes"]) for j in range(len(s["beats"]))]
    return {"durations": {k: 2.0 for k in keys}}


def serial(story, **extra):
    story = dict(story, series="PART 2 OF 4", end_label="TO BE CONTINUED", cta="PART 3 TOMORROW", **extra)
    return story


class SerialTimelineTests(unittest.TestCase):
    def test_tale_timeline_unchanged(self):
        story = base_story()
        spec, _, _ = film.build_timeline(story, voices_for(story))
        for key in ("grade", "tint", "freeze"):
            self.assertNotIn(key, spec)
        self.assertEqual(spec["moral"]["label"], "THE MORAL")

    def test_end_label_and_series_chip(self):
        story = serial(base_story())
        spec, _, _ = film.build_timeline(story, voices_for(story))
        self.assertEqual(spec["title"]["series"], "PART 2 OF 4")
        self.assertEqual(spec["moral"]["label"], "TO BE CONTINUED")
        self.assertEqual(spec["moral"]["cta"], "PART 3 TOMORROW")

    def test_freeze_inserts_hold(self):
        plain = base_story()
        _, _, plain_total = film.build_timeline(plain, voices_for(plain))
        story = serial(base_story(), freeze=True)
        spec, _, total = film.build_timeline(story, voices_for(story))
        fr = spec["freeze"]
        self.assertEqual(fr["b"] - fr["a"], round(film.FREEZE_SECONDS * film.FPS))
        self.assertEqual(fr["a"], spec["scenes"][-1]["b"])
        self.assertGreaterEqual(spec["moral"]["a"], fr["b"])
        self.assertAlmostEqual(total - plain_total, film.FREEZE_SECONDS, delta=1 / film.FPS)

    def test_grade_passes_through(self):
        story = serial(base_story(), grade="drama", tint="#3a5a9a")
        spec, _, _ = film.build_timeline(story, voices_for(story))
        self.assertEqual(spec["grade"], "drama")
        self.assertEqual(spec["tint"], "#3a5a9a")

    def test_ending_line_serial(self):
        story = dict(base_story(), end_label="THE END", moral="Who lied?")
        self.assertEqual(film._ending_line(story), "Who lied?")

    def test_drama_effects_no_happy_chime(self):
        plain = serial(base_story(), freeze=True)
        drama = serial(base_story(), freeze=True, grade="drama", tint="#3a5a9a")
        spec_p, _, total = film.build_timeline(plain, voices_for(plain))
        spec_d, _, _ = film.build_timeline(drama, voices_for(drama))
        sfx_p, _ = film.effects(spec_p, total)
        sfx_d, _ = film.effects(spec_d, total)
        at = round(spec_d["moral"]["a"] / film.FPS * film.SR)
        self.assertFalse(np.allclose(sfx_p[at:at + film.SR], sfx_d[at:at + film.SR]))
        hit = round(spec_d["freeze"]["a"] / film.FPS * film.SR)
        self.assertGreater(float(np.abs(sfx_d[hit:hit + film.SR // 4]).max()), 0.05)


class FormatRulesTests(unittest.TestCase):
    def test_story_brief_unchanged(self):
        fixtures = Path(__file__).parent / "fixtures"
        for length in ("short", "long"):
            expected = (fixtures / f"story_brief_{length}.txt").read_text(encoding="utf-8")
            self.assertEqual(film.story_brief(length), expected)

    def test_format_rules_carries_counts(self):
        rules = film.format_rules({"seconds": "60-100", "scenes": "3 or 4", "beats": "12-20", "per_scene": "3-6"}, 4)
        self.assertIn("3 or 4 scenes, 3-6 beats per scene, 12-20 beats in total", rules)
        self.assertIn("2 to 4 characters", rules)
        self.assertNotIn("Moral:", rules)


class FreezeFrameTests(unittest.TestCase):
    def test_apply_freeze_copies_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            for i in range(10):
                (d / f"f{i:04d}.jpg").write_bytes(bytes([i]) * 8)
            self.assertEqual(film.apply_freeze(d, {"a": 3, "b": 7}), 4)
            for i in range(3, 7):
                self.assertEqual((d / f"f{i:04d}.jpg").read_bytes(), bytes([3]) * 8)
            self.assertEqual((d / "f0007.jpg").read_bytes(), bytes([7]) * 8)
            self.assertEqual((d / "f0002.jpg").read_bytes(), bytes([2]) * 8)


if __name__ == "__main__":
    unittest.main()
