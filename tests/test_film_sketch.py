"""Sketch look: 16:9 hand-drawn explainer videos (tech news, IPL, money, systems, life stories)."""
import unittest

from src import film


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
        self.assertFalse(film.wants_teasers({}, "world"))


if __name__ == "__main__":
    unittest.main()
