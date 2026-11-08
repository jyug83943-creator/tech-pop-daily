import unittest

from src.run_summary import summarize


class PublicationSummaryTests(unittest.TestCase):
    def test_only_this_runs_recorded_platform_successes_count_as_uploads(self):
        history = {"videos": [{"file": "old.mp4", "video_id": "old-id"},
                              {"file": "rejected.mp4", "title": "Rejected", "upload_blocked": True, "visual_check": "WARN"},
                              {"file": "new.mp4", "title": "New", "video_id": "new-id"}]}
        text = summarize(history, ["rejected.mp4", "new.mp4"])
        self.assertIn("https://youtube.com/shorts/new-id", text)
        self.assertNotIn("old-id", text)
        self.assertIn("Actual YouTube uploads: **1**", text)
        self.assertIn("quality review blocked", text)

    def test_render_alone_is_never_reported_as_publication(self):
        self.assertIn("Actual YouTube uploads: **0**", summarize({"videos": []}, ["rendered.mp4"]))
