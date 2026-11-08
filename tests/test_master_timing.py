import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src import production_review
from src.common import load_config


class MasterTimingTests(unittest.TestCase):
    def test_audio_length_cannot_hide_a_truncated_picture_track(self):
        def frames(*args):
            yield {"size": (1080, 1920), "fps": 30, "duration": 5, "audio_codec": "aac"}
        measured = SimpleNamespace(stdout="frame=60\nprogress=end\n",
                                   stderr=json.dumps({"input_i": "-14", "input_tp": "-2"}))
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder) / "short-picture.mp4"
            video.write_bytes(b"mock master")
            with patch.object(production_review, "read_frames", frames), patch.object(production_review, "run", return_value=measured):
                report = production_review.validate_master(video, load_config(), expected_duration=5)
        self.assertEqual(report["decoded_video_frames"], 60)
        self.assertEqual(report["status"], "WARN")
        self.assertIn("decoded picture duration", " ".join(report["risks"]))
