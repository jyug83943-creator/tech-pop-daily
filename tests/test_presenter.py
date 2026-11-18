"""Presenter pieces that run without models: sets, overlays, layout, script files."""
import json
import unittest

import numpy as np

from src.common import ASSETS
from src.presenter import overlay
from src.presenter.sets import STYLES, Set


class SetsTest(unittest.TestCase):
    def test_every_style_renders(self):
        for name in STYLES:
            f = Set(name, 216, 384, seed=1).frame(1.5)
            self.assertEqual(f.shape, (384, 216, 3))
            self.assertEqual(f.dtype, np.uint8)
            self.assertGreater(f.std(), 3, name)

    def test_unknown_style_falls_back(self):
        self.assertEqual(Set("nope", 108, 192).style, "studio")


class OverlayTest(unittest.TestCase):
    def test_word_times_cover_span_in_order(self):
        w = overlay.words_with_times("In 1997, six hundred kids. Wow!", 2.0, 6.0)
        self.assertEqual(len(w), 6)
        self.assertAlmostEqual(w[0][1], 2.0)
        self.assertAlmostEqual(w[-1][2], 6.0, places=5)
        self.assertTrue(all(a[2] <= b[1] + 1e-9 for a, b in zip(w, w[1:])))

    def test_groups_break_on_punctuation(self):
        w = overlay.words_with_times("Stop. Then go there now please", 0, 3)
        g = overlay.groups(w)
        self.assertEqual([x[0] for x in g[0]], ["Stop."])
        self.assertTrue(all(len(x) <= 3 for x in g))

    def test_card_and_caption_layers(self):
        c = overlay.card({"kicker": "Japan 1997", "big": "685 kids", "sub": "taken to hospital"},
                         (40, 200, 255), (0, 0, 0), 900)
        self.assertEqual(c.shape[1], 900)
        self.assertEqual(c.shape[2], 4)
        cap = overlay.caption(("six", "hundred"), 1, (0, 230, 255), 100, 900)
        self.assertLessEqual(cap.shape[1], 900 + 100)

    def test_pop_settles(self):
        self.assertEqual(overlay.pop(-1), (0.0, 0.0))
        self.assertEqual(overlay.pop(1.0), (1.0, 1.0))


class LayoutTest(unittest.TestCase):
    META = {"crop": [218, 44, 1101, 720], "boxes": [[541, 236, 768, 599]] * 3}

    def test_short_keeps_face_below_captions_and_cards(self):
        from src.presenter.make import Layout
        L = Layout(self.META, long=False)
        self.assertEqual((L.W, L.H), (1080, 1920))
        self.assertEqual(L.oy1, 1920)
        self.assertLess(L.card_y + L.card_max_h, L.cap_y)
        self.assertLess(L.cap_y, L.face_top)
        self.assertAlmostEqual(L.face[0], 540, delta=1)

    def test_long_puts_person_right(self):
        from src.presenter.make import Layout
        L = Layout(self.META, long=True)
        self.assertGreater(L.face[0], L.W * 0.6)
        self.assertLess(L.card_x + L.card_w, L.face[0])


class ScriptsTest(unittest.TestCase):
    def test_scripts_are_valid(self):
        for p in (ASSETS / "presenter" / "scripts").glob("*.json"):
            s = json.loads(p.read_text(encoding="utf-8"))
            self.assertTrue(s["title"] and s["beats"], p.name)
            self.assertLessEqual(len(s["title"]), 70, p.name)
            for b in s["beats"]:
                self.assertTrue(b["say"].strip(), p.name)
                if "bg" in b:
                    self.assertIn(b["bg"], STYLES, p.name)
            self.assertIn(s.get("bg", "studio"), STYLES, p.name)


if __name__ == "__main__":
    unittest.main()
