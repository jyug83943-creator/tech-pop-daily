import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import cleanup


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.out, self.queue = root / "out", root / "queue"
        self.out.mkdir()
        (self.queue / "posted").mkdir(parents=True)
        for name, value in (("OUT", self.out), ("QUEUE", self.queue)):
            patch = mock.patch.object(cleanup, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.cfg = {"instagram": {"enabled": True}, "cleanup": {"enabled": True}}
        self.entry = {"file": "done.mp4", "video_id": "yt1", "ig_id": "ig1"}
        self.history = {"videos": [self.entry]}
        self.video = self.out / "done.mp4"
        self.video.write_bytes(b"video")

    def test_preview_then_apply_keeps_records_and_unposted_videos(self):
        metadata = self.video.with_suffix(".json")
        metadata.write_text('{"credits": "source"}')
        preview = self.out / "preview.mp4"
        preview.write_bytes(b"preview")
        waiting = self.queue / "done.mp4"
        waiting.write_bytes(b"pending")
        self.assertEqual(cleanup.cleanup_uploaded(self.history, self.cfg)["bytes"], 5)
        self.assertTrue(self.video.exists())
        result = cleanup.cleanup_uploaded(self.history, self.cfg, apply=True)
        self.assertEqual(result["bytes"], 5)
        self.assertFalse(self.video.exists())
        self.assertTrue(metadata.exists())
        self.assertTrue(preview.exists())
        self.assertTrue(waiting.exists())
        self.assertEqual(self.entry["video_id"], "yt1")
        self.assertEqual(cleanup.cleanup_uploaded(self.history, self.cfg, apply=True)["bytes"], 0)

    def test_missing_failed_blocked_or_ambiguous_receipts_are_kept(self):
        for changes in ({"ig_id": None}, {"video_id": None}, {"ig_error": "failed"},
                        {"upload_error": "failed"}, {"upload_blocked": True}):
            with self.subTest(changes=changes):
                history = {"videos": [dict(self.entry, **changes)]}
                self.assertEqual(cleanup.cleanup_uploaded(history, self.cfg, apply=True)["bytes"], 0)
        self.history["videos"].append({"file": "done.mp4"})
        self.assertEqual(cleanup.cleanup_uploaded(self.history, self.cfg, apply=True)["bytes"], 0)
        self.assertTrue(self.video.exists())

    def test_youtube_only_policy_and_posted_directory(self):
        self.entry.pop("ig_id")
        self.cfg["cleanup"]["require_instagram"] = False
        posted = self.queue / "posted" / "done.mp4"
        posted.write_bytes(b"copy")
        self.assertEqual(cleanup.cleanup_uploaded(self.history, self.cfg, apply=True)["bytes"], 9)
        self.assertFalse(posted.exists())

    def test_locked_file_is_reported_without_stopping_other_cleanup(self):
        with mock.patch.object(Path, "unlink", side_effect=PermissionError("locked")):
            result = cleanup.cleanup_uploaded(self.history, self.cfg, apply=True)
        self.assertEqual(len(result["errors"]), 1)
        self.assertEqual(result["bytes"], 0)
        self.assertTrue(self.video.exists())

    def test_symlink_or_junction_is_never_deleted(self):
        with mock.patch.object(Path, "is_symlink", return_value=True):
            self.assertEqual(cleanup.cleanup_uploaded(self.history, self.cfg, apply=True)["bytes"], 0)
        self.assertTrue(self.video.exists())

    def test_cloud_and_disabled_cleanup_keep_artifacts(self):
        with mock.patch.dict("os.environ", {"GITHUB_ACTIONS": "true"}):
            cleanup.after_upload(self.history, self.cfg)
        self.cfg["cleanup"]["enabled"] = False
        cleanup.after_upload(self.history, self.cfg)
        self.assertTrue(self.video.exists())


if __name__ == "__main__":
    unittest.main()
