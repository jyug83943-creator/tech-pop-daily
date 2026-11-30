import os
import unittest
from unittest import mock

from src import script_gen


class FakeResponse:
    def __init__(self, status, payload=None, headers=None, text=""):
        self.status_code, self._payload, self.headers, self.text = status, payload, headers or {}, text

    def json(self):
        return self._payload


def ok(value):
    return FakeResponse(200, {"candidates": [{"content": {"parts": [{"text": '{"v": %d}' % value}]}}]})


class GeminiCooldownTests(unittest.TestCase):
    def setUp(self):
        script_gen._COOLDOWN.clear()
        script_gen._MISSING_MODELS.clear()
        self.cfg = {"gemini": {"models": ["strong", "lite"]}}

    def run_calls(self, responses, calls):
        env = {"GEMINI_API_KEY": "key"}
        with mock.patch.dict(os.environ, env), mock.patch.object(script_gen.time, "sleep") as sleep, \
                mock.patch.object(script_gen.requests, "post", side_effect=responses) as post:
            results = [script_gen.gemini_json("p", {}, self.cfg) for _ in range(calls)]
        return results, post, sleep

    def test_rate_limited_model_is_skipped_on_the_next_call_without_sleeping(self):
        results, post, sleep = self.run_calls([FakeResponse(429), ok(1), ok(2)], 2)
        self.assertEqual(results, [{"v": 1}, {"v": 2}])
        models = [c.args[0] for c in post.call_args_list]
        self.assertEqual([m.split("/models/")[1].split(":")[0] for m in models], ["strong", "lite", "lite"])
        sleep.assert_not_called()

    def test_daily_quota_and_retry_after_set_cooldowns(self):
        daily = FakeResponse(429, text="Quota exceeded: requests per day")
        self.assertEqual(script_gen._cooldown_seconds(daily), 3600.0)
        self.assertEqual(script_gen._cooldown_seconds(FakeResponse(429, headers={"Retry-After": "120"})), 120.0)
        self.assertEqual(script_gen._cooldown_seconds(FakeResponse(429)), 60.0)

    def test_all_models_cooling_respects_retry_after_without_another_request(self):
        script_gen._COOLDOWN.update(strong=1e12, lite=1e12)
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "key"}), \
                mock.patch.object(script_gen.requests, "post") as post:
            with self.assertRaisesRegex(RuntimeError, "HTTP 429; all models cooling down"):
                script_gen.gemini_json("p", {}, self.cfg)
        post.assert_not_called()


if __name__ == "__main__":
    unittest.main()
