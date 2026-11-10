import copy
from contextlib import ExitStack
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import captions, episodes, main, news, performance, reelqueue, script_gen, shorts_playbook, tts, upload, visuals
from src.common import ROOT, load_config


class PipelineRegressionTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.bank = json.loads((ROOT / "assets/fallback_tech.json").read_text(encoding="utf-8"))

    def with_production_review(self, info):
        info["seconds"] = 21
        info["production"] = {"fullscreen": True, "animated_edit": True, "cartoon": True, "sound_effects": True}
        info["production_evidence"] = {"caption_events": 12, "cartoon_seconds": 21,
                                       "sound_levels": {"sfx_to_voice_db": -12, "voice_retimed": False, "ducking": False}}
        info["quality_checks"] = {"master": {"status": "PASS", "risks": [], "sha256": hashlib.sha256(b"test").hexdigest()}}
        for media in info.get("media", []):
            media.update(fullscreen=True, transition="cut", effect="focus")
        return info

    def test_actual_off_topic_headlines_are_rejected(self):
        for title in ("Why Racing Seabirds Get Jet Lag", "Get in the spirit with these horrors from YouTube",
                      "The director of Obsession put a new horror short on YouTube"):
            self.assertFalse(news.relevant_headline(title), title)
        self.assertTrue(news.relevant_headline("A new GPU memory design doubles bandwidth"))
        self.assertFalse(news.relevant_headline("A new GPU memory design", {"name": "AI tools and AI news"}))

    def test_news_excludes_undated_future_and_wrong_category(self):
        now = 1000000
        items = [
            {"title": "New AI software tool", "url": "https://example.com/good", "ts": now - 60},
            {"title": "New AI software tool undated", "url": "https://example.com/undated", "ts": None},
            {"title": "New AI software tool future", "url": "https://example.com/future", "ts": now + 3600},
            {"title": "A new computer mouse", "url": "https://example.com/mouse", "ts": now - 60}]
        cfg = copy.deepcopy(self.cfg)
        cfg["sources"]["rss"] = ["https://example.com/rss"]
        with patch.object(news, "fetch_feed", return_value=items), patch.object(news.time, "time", return_value=now):
            found = news.fresh_articles(cfg, set(), set(), category={"name": "AI tools and AI news"})
        self.assertEqual([row["url"] for row in found], ["https://example.com/good"])

    def test_every_fallback_passes_current_script_rules(self):
        for fact in self.bank:
            with self.subTest(fact=fact["id"]):
                self.assertEqual(script_gen.validate_script(fact, self.cfg), [])
                self.assertGreaterEqual(script_gen.quality_score(fact)[0], 80)
                self.assertTrue(fact["source_url"].startswith("https://"))
                self.assertGreaterEqual(sum(bool(s.get("onscreen")) for s in fact["sentences"]), 2)

    def test_exhausted_fallback_bank_does_not_repeat(self):
        history = {"videos": [{"topic": fact["topic"]} for fact in self.bank]}
        with self.assertRaisesRegex(RuntimeError, "exhausted"):
            script_gen.fallback_script(self.cfg, history)

    def test_rotation_stays_in_series_and_uses_matching_formats(self):
        for offset in range(50):
            category, fmt = script_gen.pick_category_and_format(self.cfg, {"videos": []}, offset)
            self.assertTrue(category.get("origins") or category.get("explain"))
            self.assertEqual(category["kind"], "wiki")
            self.assertIn(fmt["name"], self.cfg["content_strategy"]["formats"])
            # explainer formats only run in explainer categories, and vice versa
            self.assertEqual(bool(fmt.get("explainer")), bool(category.get("explain")))

    def test_visual_gate_rejects_missing_and_repeated_media(self):
        good = [{"kind": "image", "id": i, "source_url": f"https://example.com/{i}",
                 "license": "Public domain", "credit": "Archive"} for i in range(7)]
        self.assertEqual(visuals.assess_visuals(good, self.cfg)["status"], "PASS")
        self.assertEqual(visuals.assess_visuals([good[0]] * 7, self.cfg)["status"], "WARN")
        self.assertEqual(visuals.assess_visuals([{"kind": "emoji"}] * 7, self.cfg)["status"], "WARN")
        uncredited = copy.deepcopy(good)
        uncredited[0].pop("license")
        self.assertEqual(visuals.assess_visuals(uncredited, self.cfg)["status"], "WARN")

    def test_restricted_commons_licenses_are_rejected(self):
        for license_name in ("CC BY-NC 4.0", "CC BY-ND 4.0", "CC BY-SA-NC 3.0", ""):
            self.assertFalse(visuals.allowed_license(license_name), license_name)
        for license_name in ("Public domain", "CC BY-SA 4.0", "CC BY 3.0", "CC0"):
            self.assertTrue(visuals.allowed_license(license_name), license_name)

    def test_search_hits_must_describe_the_actual_object(self):
        self.assertFalse(visuals.media_matches("Computer mouse", "File:Pet mice mini.webm", "My pet mice"))
        self.assertFalse(visuals.media_matches("Computer mouse", "File:Mouse.webm", "A rodent on a desk"))
        self.assertFalse(visuals.media_matches("Apollo core rope memory", "File:Woven rope.jpg", "A rope"))
        self.assertTrue(visuals.media_matches("Engelbart wooden computer mouse",
                                            "File:The original computer mouse.jpg", "Douglas Engelbart"))
        self.assertTrue(visuals.media_matches("Apollo core rope memory", "File:AGC rope.jpg",
                                            "Apollo guidance computer core rope memory"))

    def test_queue_cannot_bypass_visual_or_title_review(self):
        fact = self.bank[1]
        media = [{"kind": "image", "source_url": f"https://example.com/{i}",
                  "license": "Public domain", "credit": "Archive"} for i in range(len(fact["sentences"]))]
        info = {"script": fact, "meta": {"title": fact["title"]}, "media": media, "scene_durations": [3] * len(media)}
        self.with_production_review(info)
        self.assertEqual(reelqueue.review_for_posting(info, self.cfg, 21), [])
        info["media"] = []
        self.assertIn("missing complete visual source review", reelqueue.review_for_posting(info, self.cfg, 21))
        info["meta"]["title"] = "x"
        self.assertIn("upload title needs review", reelqueue.review_for_posting(info, self.cfg, 21))
        info["quality_checks"] = {"visuals": {"status": "WARN", "risks": ["irrelevant footage"]}}
        self.assertIn("irrelevant footage", reelqueue.review_for_posting(info, self.cfg, 21))

    def test_metadata_keeps_series_and_credits_on_both_platforms(self):
        meta = upload.build_metadata(self.bank[1], self.cfg, ["NASA (Public domain; https://example.com/archive)"])
        for text in (meta["description"], meta["ig_caption"]):
            self.assertIn("hidden history of everyday tech", text)
            self.assertIn("Public domain", text)
            self.assertIn("AI-generated voice", text)
            self.assertNotIn("#ai", text)

    def test_performance_does_not_compare_different_video_ages_or_invent_metrics(self):
        self.assertIn("No complete measurements", performance.summarize([{"engaged_views": ""}]))
        rows = [{"title": "A", "snapshot_hours": "48", "engaged_views": "1000", "subscribers_gained": "10"},
                {"title": "B", "snapshot_hours": "168", "engaged_views": "5000", "subscribers_gained": "5"}]
        report = performance.summarize(rows)
        self.assertIn("## 48-hour snapshots", report)
        self.assertIn("## 168-hour snapshots", report)
        self.assertIn("| A | 1000 | 10.00 |", report)
        self.assertIn("| B | 5000 | 1.00 |", report)

    def test_preview_does_not_modify_live_history(self):
        fact = dict(self.bank[1], origin="fallback")
        history = {"videos": [], "recent_clip_ids": [], "recent_creatives": []}
        voice = {"duration": 21, "words": [], "sentences": [{"start": i * 3, "end": (i+1) * 3}
                                                                        for i in range(len(fact["sentences"]))]}
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder)
            def fake_render(*args, **kwargs):
                args[8].write_bytes(b"review artifact")
            with (patch("sys.argv", ["main", "--no-upload"]), patch.object(main, "OUT", dest),
                  patch.object(main, "load_history", return_value=history), patch.object(main, "save_history") as save,
                  patch.object(main.script_gen, "get_script", return_value=fact),
                  patch.object(main.episodes, "prepare_script", return_value=fact),
                  patch.object(main.tts, "synthesize", return_value=voice),
                  patch.object(main.visuals, "plan_visuals", return_value=[{"kind": "emoji"}] * 7),
                  patch.object(main.music, "get_music", return_value={}),
                  patch.object(main.captions, "build_ass", return_value=dest / "captions.ass"),
                  patch.object(main.render, "render_video", side_effect=fake_render),
                  patch.object(main.render, "extract_cover", return_value=None),
                  patch.object(main.production_review, "build_review", return_value={"status": "PASS", "risks": []}),
                  patch.object(main.upload, "upload_video") as publish):
                main.main()
                save.assert_not_called()
                publish.assert_not_called()
            self.assertEqual(history["videos"], [])

    def test_partial_platform_failure_does_not_upload_youtube_twice(self):
        fact = self.bank[1]
        info = {"script": fact, "meta": {"title": fact["title"]}, "scene_durations": [3] * len(fact["sentences"]),
                "media": [{"kind": "image", "source_url": f"https://example.com/{i}",
                           "license": "Public domain", "credit": "Archive"} for i in range(len(fact["sentences"]))]}
        self.with_production_review(info)
        history = {"videos": [], "recent_clip_ids": [], "recent_creatives": []}
        with tempfile.TemporaryDirectory() as folder:
            queue = Path(folder)
            video = queue / "test.mp4"
            video.write_bytes(b"test")
            video.with_suffix(".json").write_text(json.dumps(info), encoding="utf-8")
            with (patch.object(reelqueue, "QUEUE", queue), patch.object(reelqueue, "STATE", queue / "state.json"),
                  patch.object(reelqueue, "POSTED", queue / "posted"),
                  patch.object(reelqueue, "load_history", return_value=history),
                  patch.object(reelqueue, "save_history"), patch.object(reelqueue, "ffprobe_duration", return_value=21),
                  patch.object(reelqueue.upload, "credentials_present", return_value=True),
                  patch.object(reelqueue.upload, "instagram_present", return_value=True),
                  patch.object(reelqueue.upload, "upload_video", return_value="yt-id") as youtube,
                  patch.object(reelqueue.upload, "upload_instagram", side_effect=[RuntimeError("retry later"), "ig-id"]) as instagram):
                with self.assertRaises(SystemExit):
                    reelqueue.post(1)
                self.assertEqual(history["videos"][0]["video_id"], "yt-id")
                self.assertTrue(video.exists())
                reelqueue.post(1)
                self.assertEqual(youtube.call_count, 1)
                self.assertEqual(instagram.call_count, 2)
                self.assertTrue((queue / "posted/test.mp4").exists())

    def test_direct_upload_saves_youtube_before_instagram_and_missing_youtube_fails(self):
        for credentials in (True, False):
            with self.subTest(credentials=credentials), tempfile.TemporaryDirectory() as folder, ExitStack() as stack:
                dest = Path(folder)
                history = {"videos": [], "recent_clip_ids": [], "recent_creatives": []}
                snapshots = []
                fact = dict(self.bank[1], origin="fallback")
                voice = {"duration": 21, "words": [], "sentences": [
                    {"start": i * 3, "end": (i + 1) * 3} for i in range(len(fact["sentences"]))]}

                def instagram(*args):
                    if credentials:
                        self.assertEqual(snapshots[-1]["videos"][0]["video_id"], "yt-id")
                    raise RuntimeError("Instagram unavailable")

                stack.enter_context(patch("sys.argv", ["main"]))
                stack.enter_context(patch.dict("os.environ", {"UPLOAD": "true"}))
                mocks = [
                    (main, "OUT", {"new": dest}),
                    (main, "load_history", {"return_value": history}),
                    (main, "save_history", {"side_effect": lambda h: snapshots.append(copy.deepcopy(h))}),
                    (main.episodes, "prepare_script", {"return_value": fact}),
                    (main.episodes, "mark_published", {}),
                    (main.tts, "synthesize", {"return_value": voice}),
                    (main.shorts_playbook, "predict", {"return_value": {
                        "status": "PASS", "risks": [], "notes": [], "seconds": 21, "length_zone": "mid"}}),
                    (main.visuals, "plan_visuals", {"return_value": [{"kind": "emoji"}] * len(fact["sentences"])}),
                    (main.visuals, "assess_visuals", {"return_value": {"status": "PASS", "risks": []}}),
                    (main.music, "get_music", {"return_value": {}}),
                    (main.captions, "build_ass", {"return_value": dest / "captions.ass"}),
                    (main.render, "render_video", {"side_effect": lambda *a, **k: a[8].write_bytes(b"master")}),
                    (main.render, "extract_cover", {"return_value": None}),
                    (main.production_review, "build_review", {"return_value": {"status": "PASS", "risks": []}}),
                    (main.upload, "credentials_present", {"return_value": credentials}),
                    (main.upload, "instagram_present", {"return_value": True}),
                    (main.upload, "upload_video", {"return_value": "yt-id"}),
                    (main.upload, "upload_instagram", {"side_effect": instagram}),
                ]
                for obj, name, options in mocks:
                    stack.enter_context(patch.object(obj, name, **options))
                with self.assertRaises(SystemExit) as stopped:
                    main.main()
                self.assertEqual(stopped.exception.code, 1)
                self.assertEqual(len(history["videos"]), 1)
                self.assertIn("ig_error", snapshots[-1]["videos"][0])
                if not credentials:
                    self.assertIn("credentials missing", history["videos"][0]["upload_error"])


if __name__ == "__main__":
    unittest.main()
