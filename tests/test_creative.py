import copy
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from src import cartoon, creative, production_review, render, visuals
from src.common import load_config


class ReusableCreativeTests(unittest.TestCase):
    def test_topic_props_are_specific_and_preset_overrides_do_not_mutate_config(self):
        cfg = load_config()
        before = copy.deepcopy(cfg)
        for topic, prop in [("Computer mouse", "mouse"), ("Early internet", "network"),
                            ("Display history", "screen"), ("Apollo memory", "chip")]:
            self.assertEqual(creative.cartoon_settings(cfg, {"topic": topic})["prop"], prop)
        chosen = creative.configure(cfg, {"creative": {"preset": "playful-tech", "cartoon": {"seed": 19}}})
        self.assertEqual(chosen["cartoon"]["seed"], 19)
        self.assertEqual(chosen["cartoon"]["tunic"], "#9874e7")
        self.assertEqual(cfg, before)

    def test_customization_changes_the_animation_cache_identity(self):
        voice = {"sentences": [{"start": .12}]}
        chip = cartoon.frame_spec(voice, 3, {"prop": "chip"})
        mouse = cartoon.frame_spec(voice, 3, {"prop": "mouse"})
        self.assertNotEqual(chip, mouse)

    def test_crop_position_keeps_selected_side_visible_and_rejects_bad_values(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = Image.new("RGB", (1600, 900), "red")
            source.paste(Image.new("RGB", (800, 900), "blue"), (800, 0))
            source.save(root / "two-halves.png")
            for x, channel in [(0, 0), (1, 2)]:
                result = visuals.compose_still(root / "two-halves.png", root / f"{x}.jpg", -2, (x, .5))
                with Image.open(result) as image:
                    self.assertGreater(image.getpixel((540, 960))[channel], 180)
        for value in [(2, .5), (float("nan"), .5), [0], "center"]:
            with self.assertRaises(ValueError):
                creative.crop_position(value)

    def test_starter_never_overwrites_an_existing_project_or_invents_a_script(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "mouse.json"
            plan = creative.scaffold(path, "Computer mouse", "kinetic-tech")
            self.assertEqual(plan["assets"], {})
            self.assertEqual(plan["script"]["sentences"], [])
            with self.assertRaises(FileExistsError):
                creative.scaffold(path, "Another topic", "playful-tech")
            self.assertEqual(json.loads(path.read_text())["script"]["topic"], "Computer mouse")

    def test_fullscreen_image_reaches_frame_edges_without_letterboxing(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            original = root / "wide.png"
            Image.new("RGB", (1600, 900), (160, 110, 80)).save(original)
            result = visuals.compose_still(original, root / "full.jpg", -2)
            with Image.open(result) as image:
                self.assertEqual(image.size, (1080, 1920))
                for point in [(0, 0), (1079, 1919), (0, 960), (1079, 960)]:
                    self.assertGreater(max(image.getpixel(point)), 20)
        scenes = render.direct_scenes([{"kind": "video"}, {"kind": "image"}], load_config())
        self.assertTrue(all(s["fullscreen"] and not s["preserve_frame"] for s in scenes))

    def test_reviewer_requires_rendered_evidence_not_only_configuration_flags(self):
        cfg = load_config()
        info = {"seconds": 4, "script": {"title": "A sourced computer story", "sentences": [{"text": "A tiny computer did this job."}]},
                "scene_durations": [4], "production": {"fullscreen": True, "animated_edit": True, "cartoon": True, "sound_effects": True},
                "media": [{"kind": "image", "source_url": "https://example.com/archive", "license": "Public domain", "credit": "Archive",
                           "fullscreen": True, "transition": "cut", "effect": "focus"}]}
        report = production_review.review_production(info, cfg)
        self.assertEqual(report["status"], "WARN")
        self.assertFalse(report["checks"]["animated_captions"])
        info["production_evidence"] = {"caption_events": 8, "cartoon_seconds": 4,
                                       "sound_levels": {"sfx_to_voice_db": -12, "voice_retimed": False, "ducking": False}}
        report = production_review.review_production(info, cfg)
        self.assertEqual(report["status"], "PASS")
        self.assertTrue(all(report["checks"].values()))

    def test_replacing_a_reviewed_file_invalidates_its_publication_review(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "master.mp4"
            video.write_bytes(b"reviewed master")
            info = {"quality_checks": {"master": {"status": "PASS", "sha256": production_review.master_fingerprint(video)}}}
            self.assertEqual(production_review.review_current_master(video, info), [])
            video.write_bytes(b"different content of similar duration")
            self.assertTrue(production_review.review_current_master(video, info))


if __name__ == "__main__":
    unittest.main()
