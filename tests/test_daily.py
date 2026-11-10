import unittest
import os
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

    def test_rejections_are_excluded_only_inside_the_same_generation_run(self):
        history = {"videos": [{"topic": "Pointing stick — Part 2", "upload_blocked": True,
                                "generation_run": "slot-one"}]}
        with patch.dict(os.environ, {"TECHPOP_GENERATION_RUN": "slot-one"}):
            self.assertIn("pointing stick", script_gen.used_topics(history))
        with patch.dict(os.environ, {"TECHPOP_GENERATION_RUN": "slot-two"}):
            self.assertEqual(script_gen.used_topics(history), set())

    def test_retry_session_is_shared_within_run_and_fresh_for_next_slot(self):
        with patch.object(daily.subprocess, "run", side_effect=[SimpleNamespace(returncode=2),
                SimpleNamespace(returncode=0), SimpleNamespace(returncode=0)]) as run:
            daily.run()
            daily.run()
        sessions = [call.kwargs["env"]["TECHPOP_GENERATION_RUN"] for call in run.call_args_list]
        self.assertEqual(sessions[0], sessions[1])
        self.assertNotEqual(sessions[1], sessions[2])
