import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from src import cartoon, performance, creative, render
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

    def test_cartoon_changes_match_picture_cuts_and_humor_gets_a_reaction(self):
        script = {"topic": "Chip", "sentences": [{"text": "Click the mouse."},
                  {"text": "The network carried messages."},
                  {"text": "That software needs a coffee break.", "kind": "humor"}]}
        settings = creative.cartoon_settings({"visuals": {"fullscreen": True}}, script)
        voice = {"sentences": [{"start": .12}, {"start": 1.22}, {"start": 2.28}]}
        spec = cartoon.frame_spec(voice, 3.91, settings)
        durations = render.scene_durations(voice, 3.91)
        boundary = 0
        for shot, duration in zip(spec["shots"], durations):
            self.assertEqual(shot["a"], boundary)
            boundary += round(duration * 30)
            self.assertEqual(shot["b"], boundary)
        self.assertEqual([s["prop"] for s in spec["shots"]], ["mouse", "network", "screen"])
        self.assertEqual([s["side"] for s in spec["shots"]], ["left", "right", "left"])
        self.assertEqual(spec["shots"][-1]["pose"], "temple")
        with self.assertRaises(ValueError):
            cartoon.frame_spec({"sentences": [{"start": 0}]}, 1, settings)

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

    def test_retention_actions_use_real_measurements_and_keep_missing_values_unknown(self):
        self.assertIn("incomplete", " ".join(performance.next_edit_actions({})))
        actions = performance.next_edit_actions({"stayed_to_watch_percent": "55", "average_percentage_viewed": "70",
                                                 "retention_drop_second": "12"})
        self.assertIn("first-frame", " ".join(actions))
        self.assertIn("12s", " ".join(actions))
        self.assertNotIn("incomplete", " ".join(actions))


if __name__ == "__main__":
    unittest.main()
