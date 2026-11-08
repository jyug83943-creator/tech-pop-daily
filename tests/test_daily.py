import unittest
from types import SimpleNamespace
from unittest.mock import patch

from src import daily, script_gen


class DailyRunTests(unittest.TestCase):
    def test_quality_failure_can_retry_but_partial_upload_failure_cannot(self):
        with patch.object(daily.subprocess, "run", side_effect=[SimpleNamespace(returncode=2), SimpleNamespace(returncode=0)]) as run:
            self.assertEqual(daily.run(), 0)
            self.assertEqual(run.call_count, 2)
        with patch.object(daily.subprocess, "run", return_value=SimpleNamespace(returncode=1)) as run:
            self.assertEqual(daily.run(), 1)
            self.assertEqual(run.call_count, 1)

    def test_retry_budget_is_bounded_and_unpublished_rejections_do_not_consume_a_topic(self):
        with patch.object(daily.subprocess, "run", return_value=SimpleNamespace(returncode=2)) as run:
            self.assertEqual(daily.run(20), 2)
            self.assertEqual(run.call_count, 3)
        self.assertEqual(script_gen.used_topics({"videos": [
            {"topic": "Unpublished", "upload_blocked": True}, {"topic": "Published", "video_id": "id"}]}), {"published"})
