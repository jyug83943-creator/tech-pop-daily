import copy
import datetime as dt
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import captions, episodes, script_gen, tts
from src.common import load_config

UTC = dt.timezone.utc


class EpisodeTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.now = dt.datetime(2026, 11, 3, 12, tzinfo=UTC)
        self.state = {"active": {"series_id": "story", "gap_days": 2, "parts": [
            {"script": {"topic": "Part one", "episode": {"series_id": "story", "part": 1, "total_parts": 2}},
             "published_at": None, "video_url": None},
            {"script": {"topic": "Part two", "episode": {"series_id": "story", "part": 2, "total_parts": 2}},
             "published_at": None, "video_url": None}]}}

    def test_first_part_ready_but_second_waits_from_actual_publication(self):
        self.assertEqual(episodes.next_ready(self.state, self.now)["episode"]["part"], 1)
        first = self.state["active"]["parts"][0]
        first.update(published_at=self.now.isoformat(), video_url="https://youtube.com/shorts/first")
        self.assertIsNone(episodes.next_ready(self.state, self.now + dt.timedelta(hours=47, minutes=59)))
        ready = episodes.next_ready(self.state, self.now + dt.timedelta(days=2))
        self.assertEqual(ready["episode"]["part"], 2)
        self.assertEqual(ready["episode"]["previous_url"], first["video_url"])

    def test_failed_upload_does_not_advance_series(self):
        script = self.state["active"]["parts"][0]["script"]
        with patch.object(episodes, "load_state", return_value=self.state), patch.object(episodes, "save_state") as save:
            episodes.mark_published(script, now=self.now)
            save.assert_not_called()
        self.assertIsNone(self.state["active"]["parts"][0]["published_at"])

    def test_rejected_due_episode_uses_standalone_without_advancing_series(self):
        history = {"videos": [{"topic": "Part one", "upload_blocked": True,
                                "generation_run": "current-slot"}]}
        before = copy.deepcopy(self.state)
        with (patch.dict(os.environ, {"TECHPOP_GENERATION_RUN": "current-slot"}),
              patch.object(episodes, "load_state", return_value=self.state),
              patch.object(episodes.script_gen, "get_script", return_value={"topic": "standalone"}),
              patch.object(episodes, "save_state") as save):
            self.assertEqual(episodes.prepare_script(self.cfg, history, persist=True)["topic"], "standalone")
            save.assert_not_called()
        self.assertEqual(self.state, before)

    def test_explicit_publish_cannot_release_a_sequel_early(self):
        script = self.state["active"]["parts"][1]["script"]
        with patch.object(episodes, "load_state", return_value=self.state):
            self.assertIn("previous part has not been published", episodes.release_risks(script, self.now))
            self.state["active"]["parts"][0]["published_at"] = self.now.isoformat()
            self.assertTrue(episodes.release_risks(script, self.now + dt.timedelta(days=1)))
            self.assertEqual(episodes.release_risks(script, self.now + dt.timedelta(days=2)), [])

    def test_publication_retry_preserves_original_release_time(self):
        script = self.state["active"]["parts"][0]["script"]
        with patch.object(episodes, "load_state", return_value=self.state), patch.object(episodes, "save_state"):
            episodes.mark_published(script, video_id="first", now=self.now)
            episodes.mark_published(script, video_id="first", now=self.now + dt.timedelta(days=1))
        self.assertEqual(self.state["active"]["parts"][0]["published_at"], self.now.isoformat())

    def test_instagram_publish_does_not_overwrite_youtube_previous_part_url(self):
        script = self.state["active"]["parts"][0]["script"]
        with patch.object(episodes, "load_state", return_value=self.state), patch.object(episodes, "save_state"):
            episodes.mark_published(script, video_id="youtube-one", now=self.now)
            episodes.mark_published(script, ig_id="instagram-one", now=self.now)
        part = self.state["active"]["parts"][0]
        self.assertEqual(part["video_url"], "https://youtube.com/shorts/youtube-one")
        self.assertEqual(part["instagram_id"], "instagram-one")

    def test_regular_reels_continue_between_parts(self):
        self.state["active"]["parts"][0]["published_at"] = dt.datetime.now(UTC).isoformat()
        with (patch.object(episodes, "load_state", return_value=self.state),
              patch.object(episodes.script_gen, "get_script", return_value={"topic": "standalone"}) as standalone,
              patch.object(episodes, "build_series") as build):
            self.assertEqual(episodes.prepare_script(self.cfg, {"videos": []})["topic"], "standalone")
            standalone.assert_called_once()
            build.assert_not_called()

    def test_one_narrator_is_stable_throughout_a_series(self):
        first = tts.select_profile(self.cfg, "same-series")
        second = tts.select_profile(self.cfg, "same-series")
        self.assertEqual(first["voice"], second["voice"])
        self.assertLess(first["voice"]["pitch_semitones"], 0)
        selected = {tts.select_profile(self.cfg, f"story-{i}")["voice"]["profile_name"] for i in range(30)}
        self.assertEqual(len(selected), len(self.cfg["voice"]["profiles"]))

    def test_cta_is_visible_without_covering_main_captions(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "captions.ass"
            captions.build_ass([], "TECH HISTORY", "@TechPopDaily", 20, target,
                               end_overlay="FOLLOW FOR MORE HIDDEN TECH HISTORY")
            text = target.read_text(encoding="utf-8")
            self.assertIn("FOLLOW FOR MORE HIDDEN TECH HISTORY", text)
            self.assertIn("pos(540,1570)", text)
            self.assertIn("0:00:17.80", text)

    def test_cta_overlay_honours_configured_duration(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "captions.ass"
            captions.build_ass([], "TECH HISTORY", "@TechPopDaily", 20, target,
                               end_overlay="FOLLOW FOR MORE", overlay_seconds=1.25)
            self.assertIn("0:00:18.75", target.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
