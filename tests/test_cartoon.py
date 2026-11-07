import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from src import cartoon, performance
from src.common import ASSETS


class CartoonTests(unittest.TestCase):
    def test_phrase_boundaries_drive_reactions_without_changing_voice_timing(self):
        voice = {"sentences": [{"start": .12}, {"start": 2.3}, {"start": 4.1}]}
        spec = cartoon.frame_spec(voice, 6)
        self.assertEqual(spec["frames"], 180)
        self.assertEqual(spec["shots"][0]["a"], 0)
        for shot, sentence in zip(spec["shots"][1:], voice["sentences"][1:]):
            lead = sentence["start"] * 30 - shot["a"]
            self.assertGreaterEqual(lead, 0)
            self.assertLessEqual(lead, 3)
        self.assertEqual(spec["shots"][-1]["b"], 180)

    def test_music_and_sfx_levels_and_stereo_voice_are_preserved(self):
        source = importlib.util.spec_from_file_location("kit_mix_test", ASSETS / "cartoon-kit/tools/mix.py")
        mixer = importlib.util.module_from_spec(source)
        source.loader.exec_module(mixer)
        t = np.arange(48000) / 48000
        mono = (.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
        voice = np.stack((mono, -mono), axis=1)
        original = voice.copy()
        bed = np.repeat((.2 * np.sin(2 * np.pi * 110 * t))[:, None], 2, axis=1)
        effects = np.zeros_like(voice)
        effects[:5000] = .8
        mixed, levels = mixer.lock_levels(voice, bed, effects)
        self.assertEqual(len(mixed), len(voice))
        np.testing.assert_array_equal(voice, original)
        self.assertAlmostEqual(levels["music_to_voice_db"], -6.0206, places=3)
        self.assertLessEqual(levels["sfx_to_voice_db"], -6.0205)
        self.assertLessEqual(levels["sfx_peak_to_voice_peak"], .70001)
        self.assertLessEqual(float(np.max(np.abs(mixed))), .84001)
        self.assertFalse(levels["voice_retimed"])
        self.assertFalse(levels["ducking"])

    def test_incomplete_animation_is_not_reused_as_a_completed_render(self):
        with tempfile.TemporaryDirectory() as folder:
            work = Path(folder)
            (work / "cartoon-overlay.mov").write_bytes(b"old incomplete render")
            voice = {"sentences": [{"start": 0}]}
            with patch.object(cartoon, "prepare", side_effect=RuntimeError("prepare needed")) as prepare:
                with self.assertRaisesRegex(RuntimeError, "prepare needed"):
                    cartoon.render(voice, 2, work)
                prepare.assert_called_once()

    def test_retention_and_variants_do_not_invent_unknown_values(self):
        text = performance.summarize([{"title": "A", "engaged_views": "100", "subscribers_gained": "2",
                                       "snapshot_hours": "48", "average_percentage_viewed": "130", "variant": "hook A"}])
        self.assertIn("unknown | 130", text)
        self.assertIn("hook A", text)
        self.assertIn("1.00×", text)


if __name__ == "__main__":
    unittest.main()
