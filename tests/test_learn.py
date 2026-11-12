import time
import unittest

from src import learn, shorts_playbook

NOW = time.mktime(time.strptime("2026-11-20 12:00", "%Y-%m-%d %H:%M"))


def vid(day, key, views, hook="a"):
    return {"date": f"2026-11-{day:02d} 12:00", "hook_type": hook, "format": key, "video_id": f"v{day}{views}",
            "stats": {"views": views, "at": 0}}


class LearnTest(unittest.TestCase):
    def test_no_weights_without_enough_data(self):
        self.assertEqual(learn.weights({"videos": [vid(1, "x", 100)]}, "format", now=NOW), {})

    def test_young_videos_ignored(self):
        v = vid(20, "x", 999)
        self.assertIsNone(learn.views_per_day(v, now=NOW))

    def test_better_option_gets_higher_weight_and_is_clamped(self):
        vids = [vid(d, "win", 7000) for d in (1, 2, 3)] + [vid(d, "lose", 100) for d in (4, 5, 6)]
        w = learn.weights({"videos": vids}, "format", now=NOW)
        self.assertGreater(w["win"], w["lose"])
        self.assertTrue(0.5 <= w["lose"] <= w["win"] <= 2.0)

    def test_thin_option_keeps_default(self):
        vids = [vid(d, "a", 500) for d in (1, 2, 3, 4)] + [vid(5, "b", 5000), vid(6, "c", 10)]
        w = learn.weights({"videos": vids}, "format", now=NOW)
        self.assertNotIn("b", w)

    def test_hook_mechanism_stable_and_tilted(self):
        names = [h["name"] for h in shorts_playbook.HOOK_TYPES]
        self.assertEqual(shorts_playbook.hook_mechanism("t"), shorts_playbook.hook_mechanism("t"))
        heavy = {n: 0.5 for n in names}
        heavy[names[0]] = 2.0
        picks = [shorts_playbook.hook_mechanism(f"s{i}", heavy)["name"] for i in range(300)]
        self.assertGreater(picks.count(names[0]), 300 / len(names))

    def test_refresh_stats_stores_counts(self):
        class Resp:
            def execute(self_):
                return {"items": [{"id": "abc", "statistics": {"viewCount": "42", "likeCount": "3"}}]}

        class Videos:
            def list(self_, **kw):
                return Resp()

        class Client:
            def videos(self_):
                return Videos()

        h = {"videos": [{"video_id": "abc", "date": "2026-11-01 10:00"}]}
        self.assertEqual(learn.refresh_stats(h, client=Client(), now=NOW), 1)
        self.assertEqual(h["videos"][0]["stats"]["views"], 42)

    def test_refresh_failure_is_silent(self):
        h = {"videos": [{"video_id": "abc", "date": "2026-11-01 10:00"}]}
        self.assertEqual(learn.refresh_stats(h, client=object(), now=NOW), 0)


if __name__ == "__main__":
    unittest.main()
