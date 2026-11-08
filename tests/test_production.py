import json
import math
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src import captions, media_library, production_review, render
from src.common import load_config, run


class ProductionTests(unittest.TestCase):
    def test_library_preserves_credit_and_never_matches_an_unrelated_subject(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "original.jpg"
            from PIL import Image
            Image.new("RGB", (80, 80), "navy").save(source)
            record = {"path": str(source), "kind": "image", "credit": "Museum / Commons",
                      "source_url": "https://commons.wikimedia.org/wiki/File:Mouse.jpg", "license": "CC BY-SA 4.0"}
            with patch.object(media_library, "LIBRARY", root / "library"):
                saved = media_library.add([record], "Computer mouse")[0]
                found = media_library.find(["computer   MOUSE"], set())
                self.assertEqual(found["credit"], record["credit"])
                self.assertEqual(found["source_url"], record["source_url"])
                self.assertEqual(Path(found["path"]).read_bytes(), source.read_bytes())
                self.assertIsNone(media_library.find(["Pet mouse"], set()))
                self.assertIsNone(media_library.find(["Computer mouse"], {saved["id"]}))
                again = media_library.add([record], "Engelbart mouse")[0]
                self.assertEqual(len(media_library.records()), 1)
                self.assertIn("Computer mouse", again["subjects"])

    def test_library_rejects_restricted_licenses_and_fake_nasa_permission(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "image.jpg"
            source.write_bytes(b"not downloaded")
            with patch.object(media_library, "LIBRARY", root / "library"):
                for license_name in ("CC BY-NC 4.0", "NASA media usage guidelines"):
                    with self.assertRaises(ValueError):
                        media_library.add([{"path": str(source), "kind": "image", "credit": "Someone",
                                            "source_url": "https://example.com/image", "license": license_name}], "Computer")

    def test_media_planning_retries_aliases_of_the_same_source_before_reusing_a_picture(self):
        from src import visuals
        records = [{"kind": "video", "path": Path("source.mp4"), "id": name, "source_url": url,
                    "credit": "Archive", "license": "Public domain"}
                   for name, url in [("library-copy", "https://example.com/one"),
                                     ("different-id-same-source", "https://example.com/one"),
                                     ("fresh-source", "https://example.com/two")]]
        script = {"topic": "Computer mouse", "sentences": [{"visual": "Computer mouse"}] * 2}
        with tempfile.TemporaryDirectory() as folder, patch.object(media_library, "find", side_effect=records) as find:
            scenes = visuals.plan_visuals(script, [2, 2], load_config(), {}, Path(folder), offline=True)
        self.assertEqual(find.call_count, 3)
        self.assertEqual(len({s["source_url"] for s in scenes}), 2)
        self.assertEqual(visuals.assess_visuals(scenes, load_config())["status"], "PASS")

    def test_every_edit_gets_motion_transitions_and_effects_without_mutating_sources(self):
        sources = [{"kind": "image"} for _ in range(6)]
        directed = render.direct_scenes(sources, load_config())
        self.assertTrue(all(m["motion"] in ("push", "pull") for m in directed))
        self.assertTrue(any(m["transition"] == "fade-in" for m in directed))
        self.assertEqual(sum(m["effect"] == "impact" for m in directed), 1)
        self.assertEqual(sources, [{"kind": "image"}] * 6)
        directed[0].update(motion="hold", effect="none", transition="dip")
        repeated = render.direct_scenes(directed, load_config())
        self.assertEqual(repeated, directed)

    def test_flow_director_paces_hook_long_shots_and_quick_transitions(self):
        sources = [{"kind": "image"} for _ in range(6)]
        durations = [2.0, 1.0, 3.0, 2.0, 2.0, 2.0]
        directed = render.direct_scenes(sources, load_config(), durations)
        self.assertEqual((directed[0]["motion"], directed[0]["motion_curve"]), ("push", "ease"))
        self.assertGreaterEqual(directed[0]["zoom_amount"], .06)
        self.assertEqual(directed[2]["motion"], "punch")
        self.assertTrue(directed[3]["motion"].startswith("drift"))
        self.assertLessEqual(directed[1]["transition_seconds"], .12)
        long_run = render.direct_scenes([{"kind": "image"} for _ in range(6)], load_config(), [3.0] * 6)
        motions = [m["motion"] for m in long_run]
        self.assertFalse(any(x == y == "punch" for x, y in zip(motions, motions[1:])))
        self.assertGreaterEqual(motions.count("punch"), 1)
        self.assertEqual(sources, [{"kind": "image"}] * 6)
        self.assertEqual(render.direct_scenes(directed, load_config(), durations), directed)

    def test_story_beats_direct_the_joke_and_the_call_to_action(self):
        sources = [{"kind": "image"} for _ in range(6)]
        durations = [2.0, 2.0, 3.0, 2.0, 2.0, 2.0]
        beats = ["fact", "fact", "fact", "humor", "fact", "cta"]
        directed = render.direct_scenes(sources, load_config(), durations, beats)
        self.assertEqual(directed[3]["transition"], "cut")
        self.assertIn(directed[3]["motion"], ("punch", "drift-right"))
        self.assertEqual(directed[3]["effect"], "impact")
        self.assertEqual(directed[4]["effect"], "none")
        self.assertEqual(directed[5]["transition"], "dissolve")
        self.assertEqual(sum(m["effect"] == "impact" for m in directed), 1)

    def test_new_camera_moves_and_shaped_transitions_render_valid_filters(self):
        self.assertIn("cos(PI*", render.camera_zoom({"motion": "punch"}, 90))
        self.assertEqual(render.camera_zoom({"motion": "drift-left", "zoom_amount": .04}, 90), "1+0.0600")
        self.assertIn("(1-", render.camera_pan({"motion": "drift-right"}, 90))
        self.assertIsNone(render.camera_pan({"motion": "push"}, 90))
        with self.assertRaises(ValueError):
            render.camera_zoom({"motion": "spin"}, 90)
        from src import creative
        self.assertTrue(set(creative.XFADE_TRANSITIONS) <= set(creative.TRANSITIONS))

    def test_cuts_stay_on_frames_without_accumulating_drift(self):
        voice = {"sentences": [{"start": 0.12 + i * 0.417} for i in range(60)]}
        total = 25.19
        durations = render.scene_durations(voice, total)
        self.assertEqual(len(durations), 60)
        self.assertTrue(all(abs(d * 30 - round(d * 30)) < 1e-8 for d in durations))
        self.assertAlmostEqual(sum(durations), math.ceil(total * 30) / 30)
        self.assertLess(abs(sum(durations) - total), 1 / 30)

    def test_invalid_timelines_are_rejected_instead_of_stretched(self):
        for voice, total in [({"sentences": []}, 1),
                             ({"sentences": [{"start": 0}, {"start": 2}]}, 1),
                             ({"sentences": [{"start": 0}, {"start": 0.01}]}, 1)]:
            with self.assertRaises(ValueError):
                render.scene_durations(voice, total)

    def test_caption_time_rounding_carries_into_next_minute(self):
        self.assertEqual(captions._ass_time(59.999), "0:01:00.00")
        self.assertEqual(captions._ass_time(3599.999), "1:00:00.00")

    def test_long_caption_fits_its_actual_font_and_entrance(self):
        for name, size in [("Anton", 108), ("Poppins Black", 100)]:
            text = "ELECTROMAGNETIC"
            fitted = captions._fit_size(text, name, size, 900, spacing=8)
            font = captions._font(name, fitted)
            self.assertIsNotNone(font)
            self.assertLessEqual((font.getlength(text) + (len(text) - 1) * 8) * 1.12, 900)

    def test_text_cannot_inject_ass_commands_or_extra_events(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "captions.ass"
            captions.build_ass([], r"{\pos(0,0)}TITLE" + "\nDialogue: bad", r"@test\N{bad}", 2, target)
            events = [line for line in target.read_text(encoding="utf-8").splitlines() if line.startswith("Dialogue:")]
            self.assertEqual(len(events), 2)
            self.assertNotIn(r"\pos(0,0)", "\n".join(events))
            self.assertNotIn(r"\N", "\n".join(events))

    def test_master_review_flags_bad_export_and_silent_audio(self):
        def frames(*args):
            yield {"size": (640, 480), "fps": 24, "duration": 5, "audio_codec": "aac"}
        measurement = SimpleNamespace(stderr=json.dumps({"input_i": "-inf", "input_tp": "-inf"}))
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "bad.mp4"
            video.write_bytes(b"mock")
            with patch.object(production_review, "read_frames", frames), patch.object(production_review, "run", return_value=measurement):
                report = production_review.validate_master(video, load_config(), 3)
        self.assertEqual(report["status"], "WARN")
        self.assertEqual(report["full_decode"], "PASS")
        self.assertGreaterEqual(len(report["risks"]), 4)
        self.assertIsNone(report["audio"]["integrated_lufs"])
        json.dumps(report, allow_nan=False)

    def test_broken_master_never_passes_review(self):
        with patch.object(production_review, "read_frames", side_effect=OSError("broken")):
            report = production_review.validate_master(Path("missing.mp4"), load_config())
        self.assertEqual(report["status"], "WARN")
        self.assertEqual(report["full_decode"], "FAIL")

    def test_frozen_and_black_spans_block_an_otherwise_valid_master(self):
        def frames(*args):
            yield {"size": (1080, 1920), "fps": 30, "duration": 5, "audio_codec": "aac"}
        measurement = SimpleNamespace(stderr=("freeze_start: 1.2\nblack_start: 3.0 black_end: 3.4\n"
                                              + json.dumps({"input_i": "-14", "input_tp": "-1.5"})))
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "stalled.mp4"
            video.write_bytes(b"mock")
            with patch.object(production_review, "read_frames", frames), patch.object(production_review, "run", return_value=measurement):
                report = production_review.validate_master(video, load_config(), 5)
        self.assertEqual(report["status"], "WARN")
        self.assertEqual(report["visual_continuity"]["freeze_start_seconds"], [1.2])
        self.assertEqual(report["visual_continuity"]["black_gap_start_seconds"], [3.0])

    def test_hot_export_is_pulled_under_the_true_peak_gate_without_touching_video(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "hot.mp4"
            run(["ffmpeg", "-y", "-v", "error",
                 "-f", "lavfi", "-i", "color=c=black:s=64x64:r=10:d=2",
                 "-f", "lavfi", "-i", "aevalsrc=0.95*sin(2*PI*1000*t):s=48000:d=2",
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                 "-shortest", str(video)])
            self.assertGreater(render.measure_true_peak(video), -1.0)
            peak = render.limit_true_peak(video)
            self.assertLessEqual(peak, -1.2)
            self.assertLessEqual(render.measure_true_peak(video), -1.2)
            meta = next(production_review.read_frames(str(video)))
            self.assertEqual(meta["audio_codec"], "aac")
            self.assertAlmostEqual(meta["duration"], 2.0, delta=.15)
            self.assertEqual(meta["size"], (64, 64))

    def test_quiet_export_is_left_byte_identical(self):
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "quiet.mp4"
            run(["ffmpeg", "-y", "-v", "error",
                 "-f", "lavfi", "-i", "color=c=black:s=64x64:r=10:d=2",
                 "-f", "lavfi", "-i", "aevalsrc=0.3*sin(2*PI*1000*t):s=48000:d=2",
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(video)])
            before = video.read_bytes()
            render.limit_true_peak(video)
            self.assertEqual(video.read_bytes(), before)

    def test_archival_artifact_and_preview_samples_keep_first_and_last_beats(self):
        info = {"script": {"sentences": [{"text": "Hook"}, {"text": "Reveal"}]},
                "sources": {"a": {"kind": "video", "source_url": "https://example.com/source"}},
                "shots": [{"asset": "a", "seconds": 2}, {"asset": "a", "seconds": 3}]}
        shots = production_review.shots_from_artifact(info)
        self.assertEqual([s["start"] for s in shots], [0, 2])
        self.assertEqual(shots[-1]["end"], 5)
        times = production_review.sample_times(shots, 5)
        self.assertLessEqual(times[0], 0.1)
        self.assertGreater(times[-1], 4.8)


if __name__ == "__main__":
    unittest.main()
