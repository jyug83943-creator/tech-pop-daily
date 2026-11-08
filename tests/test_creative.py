import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from src import cartoon, creative, production_review, render, visuals
from src.common import load_config


class ReusableCreativeTests(unittest.TestCase):
    def test_topic_props_are_specific_and_preset_overrides_do_not_mutate_config(self):
        cfg = load_config()
        before = copy.deepcopy(cfg)
        for topic, prop in [("Computer mouse", "mouse"), ("Early internet", "network"),
                            ("Display history", "screen"), ("Apollo memory", "chip"),
                            ("Trojan Room coffee pot", "coffee")]:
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

    def test_shared_edit_recipe_precedence_and_repeat_configuration(self):
        cfg = load_config()
        cfg["captions"] = {"width": 820}
        chosen = creative.configure(cfg, {"creative": {"preset": "playful-tech",
                                             "editing": {"fade_every": 0, "transition_cycle": []},
                                             "captions": {"max_words": 4}}})
        self.assertEqual(chosen["editing"]["zoom_amount"], .055)
        self.assertEqual(chosen["editing"]["transition_cycle"], [])
        options = creative.caption_options(chosen)
        self.assertEqual((options["cap_y"], options["theme"], options["max_words"], options["caption_width"]),
                         (1300, 3, 4, 820))
        self.assertEqual(creative.configure(chosen), chosen)
        scenes = render.direct_scenes([{"kind": "video"}] * 5, chosen)
        self.assertTrue(all(s["transition"] == "cut" for s in scenes))
        self.assertTrue(all(s["zoom_amount"] == .055 for s in scenes))

    def test_each_reel_changes_coordinated_dimensions_and_recipe_is_reproducible(self):
        cfg = load_config()
        before = copy.deepcopy(cfg)
        recent = []
        for i in range(20):
            chosen = creative.for_reel(cfg, str(i), recent)
            recipe = chosen["creative"]["recipe"]
            if recent:
                for key in ("preset", "font_name", "palette", "entrance", "pattern", "voice", "humor"):
                    self.assertNotEqual(recipe[key], recent[-1][key], key)
            recent.append(recipe)
        sample = creative.for_reel(cfg, "sample")
        self.assertEqual(sample, creative.for_reel(cfg, "sample"))
        self.assertEqual(creative.configure(sample), sample)
        self.assertEqual(cfg, before)
        catalog = creative.style_catalog(cfg, 1000)
        self.assertEqual(len(catalog), 1000)
        self.assertEqual(len({tuple(r[k] for k in ("preset", "font_name", "palette", "entrance", "pattern")) for r in catalog}), 1000)

    def test_each_reel_changes_whole_frame_look_and_closer(self):
        cfg = load_config()
        recent = []
        for i in range(12):
            chosen = creative.for_reel(cfg, f"look-{i}", recent)
            recipe = chosen["creative"]["recipe"]
            if recent:
                for key in ("grade", "frame", "caption_zone", "mascot", "closing"):
                    self.assertNotEqual(recipe[key], recent[-1][key], key)
            self.assertEqual(chosen["captions"]["y"], creative.CAPTION_ZONES[recipe["caption_zone"]])
            self.assertEqual(chosen["cartoon"]["host_scale"], creative.MASCOT_SIZES[recipe["mascot"]])
            self.assertTrue(creative.look_filter(chosen).startswith(creative.GRADES[recipe["grade"]]))
            self.assertEqual(creative.closing_line(chosen), recipe["closing"])
            recent.append(recipe)
        part_one = {"episode": {"part": 1, "total_parts": 2}}
        self.assertIn("PART 2", creative.closing_line(chosen, part_one))
        part_one["episode"]["gap_days"] = 1
        self.assertIn("IN 1 DAY", creative.closing_line(chosen, part_one))
        self.assertEqual(creative.closing_line(chosen, {"episode": {"part": 2, "total_parts": 2}}), recipe["closing"])
        self.assertIsNone(creative.look_filter({}))

    def test_unsafe_edit_recipes_fail_before_rendering(self):
        for section, key, value in [("editing", "zoom_amount", float("nan")),
                                    ("editing", "zoom_amount", .5),
                                    ("editing", "fade_every", 1.5),
                                    ("captions", "max_words", 0),
                                    ("captions", "y", 1800),
                                    ("captions", "width", 1100)]:
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                creative.configure({section: {key: value}})

    def test_video_camera_obeys_hold_pull_and_animation_off(self):
        with tempfile.TemporaryDirectory() as folder:
            for motion in ("push", "pull", "hold"):
                with patch.object(render, "ffprobe_duration", return_value=3), \
                     patch.object(render, "_probe_size", return_value=(1080, 1920)), \
                     patch.object(render, "run") as run:
                    render.render_scene({"kind": "video", "path": "source.mp4", "fullscreen": True,
                                         "motion": motion, "zoom_amount": .055}, 1, 0, Path(folder))
                    command = run.call_args.args[0]
                    filters = command[command.index("-vf") + 1]
                    if motion == "hold":
                        self.assertNotIn("zoompan", filters)
                    else:
                        self.assertIn(render.camera_zoom({"motion": motion, "zoom_amount": .055}, 30), filters)
        directed = render.direct_scenes([{"kind": "video"}, {"kind": "image"}],
                                        {"visuals": {"animated_edit": False}})
        self.assertTrue(all(s["motion"] == "hold" for s in directed))
        self.assertTrue(all(s["effect"] == "none" for s in directed))

    def test_caption_recipe_changes_grouping_and_retains_word_timing(self):
        from src import captions
        words = [{"text": text, "start": i * .3, "end": (i + 1) * .3, "sent": 0}
                 for i, text in enumerate(["a", "tiny", "chip"])]
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "captions.ass"
            captions.build_ass(words, "", "", 1.2, target, max_words=1, caption_width=800)
            events = [line for line in target.read_text().splitlines() if ",Cap," in line]
            self.assertEqual(len(events), 3)
            for event, word in zip(events, words):
                self.assertIn("," + captions._ass_time(word["start"]) + ",", event)
                self.assertIn(word["text"].upper(), event)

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
