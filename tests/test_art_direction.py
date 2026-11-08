import tempfile
import unittest
from pathlib import Path

from src import captions, creative
from src.common import load_config


class ArtDirectionTests(unittest.TestCase):
    def test_presets_change_composition_casing_headline_and_cartoon_staging(self):
        directions = []
        for name in creative.presets():
            cfg = creative.configure(load_config(), {"creative": {"preset": name}})
            cap = cfg["captions"]
            directions.append((cap["layout"], cap["casing"], cap["headline_style"], cfg["cartoon"]["stage_layout"]))
        self.assertEqual(len(set(directions)), 3)

    def test_headline_clears_after_hook_and_documentary_text_preserves_names(self):
        cfg = creative.configure(load_config(), {"creative": {"preset": "cinematic-tech"}})
        words = [{"text": word, "start": i * .3, "end": (i + 1) * .3, "sent": 0}
                 for i, word in enumerate(["NASA", "built", "it."])]
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "captions.ass"
            captions.build_ass(words, "A real prototype", "@TechPopDaily", 20, target, **creative.caption_options(cfg))
            text = target.read_text(encoding="utf-8")
        headline = next(line for line in text.splitlines() if line.startswith("Dialogue:") and ",Label," in line)
        self.assertIn(",0:00:02.80,Label,", headline)
        caption_events = [line for line in text.splitlines() if line.startswith("Dialogue:") and ",Cap," in line]
        self.assertTrue(all(r"\an4\pos(110,1320)" in line for line in caption_events))
        self.assertIn("NASA", "\n".join(caption_events))
        self.assertIn("built", "\n".join(caption_events))
        self.assertNotIn("BUILT", "\n".join(caption_events))

    def test_direction_survives_style_mixing_and_bad_layouts_fail_before_render(self):
        for name in creative.presets():
            cfg = creative.for_reel(load_config(), "art-check", preset=name)
            self.assertEqual(cfg["cartoon"]["stage_layout"], creative.presets()[name]["cartoon"]["stage_layout"])
            self.assertEqual(creative.configure(cfg), cfg)
        with self.assertRaises(ValueError):
            creative.configure({"captions": {"layout": "offscreen"}})
