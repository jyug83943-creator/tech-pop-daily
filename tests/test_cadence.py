import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from src import cadence, script_gen

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc).timestamp()


def at(hours_ago):
    return datetime.fromtimestamp(NOW - hours_ago * 3600, timezone.utc).strftime("%Y-%m-%d %H:%M")


def short(hours_ago, vid, views=None):
    rec = {"date": at(hours_ago), "video_id": vid, "title": vid}
    if views is not None:
        rec["stats"] = {"views": views}
    return rec


CFG = {"cadence": {"max_per_week": 7, "spread_evenly": False}}  # isolate the gap rules


class CadenceTest(unittest.TestCase):
    def test_empty_history_posts(self):
        self.assertTrue(cadence.decide({}, CFG, NOW)[0])

    def test_24h_gap(self):
        self.assertFalse(cadence.decide({"videos": [short(10, "a")]}, CFG, NOW)[0])
        self.assertTrue(cadence.decide({"videos": [short(23, "a")]}, CFG, NOW)[0])  # 1.5 h grace for late cron
        self.assertTrue(cadence.decide({"videos": [short(30, "a")]}, CFG, NOW)[0])

    def test_unposted_and_blocked_entries_do_not_count(self):
        h = {"videos": [short(100, "a"), {"date": at(2), "video_id": None, "upload_blocked": True}]}
        self.assertTrue(cadence.decide(h, CFG, NOW)[0])

    def test_serial_parts_count_with_iso_time(self):
        h = {"videos": [short(100, "a")], "serials": [{"video_id": "s", "date": at(5)[:10],
             "published_at": datetime.fromtimestamp(NOW - 5 * 3600, timezone.utc).isoformat()}]}
        ok, why = cadence.decide(h, CFG, NOW)
        self.assertFalse(ok)
        self.assertIn("5.0 h", why)

    def test_scheduled_release_counts_at_publish_time(self):
        h = {"videos": [{"date": at(40), "video_id": "x", "publish_at": "2026-12-10T11:07:00Z"}]}
        self.assertFalse(cadence.decide(h, CFG, NOW)[0])

    def test_winner_gets_48h(self):
        refs = [short(200 + i * 30, f"r{i}", views=100) for i in range(5)]
        winner = {"videos": refs + [short(30, "w", views=300)]}
        ok, why = cadence.decide(winner, CFG, NOW)
        self.assertFalse(ok)
        self.assertIn("winner", why)
        self.assertTrue(cadence.decide({"videos": refs + [short(47, "w", views=300)]}, CFG, NOW)[0])
        normal = {"videos": refs + [short(30, "n", views=150)]}
        self.assertTrue(cadence.decide(normal, CFG, NOW)[0])

    def test_no_winner_hold_without_enough_reference_views(self):
        h = {"videos": [short(200, "r", views=10), short(30, "w", views=900)]}
        self.assertTrue(cadence.decide(h, CFG, NOW)[0])

    def test_weekly_cap_and_even_spread(self):
        cfg = {"cadence": {"max_per_week": 4}}
        four = {"videos": [short(h, f"v{h}") for h in (150, 110, 80, 50)]}
        ok, why = cadence.decide(four, cfg, NOW)
        self.assertFalse(ok)
        self.assertIn("cap 4", why)
        self.assertFalse(cadence.decide({"videos": [short(30, "a")]}, cfg, NOW)[0])  # 168/4 = 42 h spread
        self.assertTrue(cadence.decide({"videos": [short(41, "a")]}, cfg, NOW)[0])

    def test_disabled_and_force(self):
        h = {"videos": [short(1, "a")]}
        self.assertTrue(cadence.decide(h, {"cadence": {"enabled": False}}, NOW)[0])
        with patch.dict("os.environ", {"FORCE_POST": "true"}):
            self.assertTrue(cadence.gate(h, CFG, log=lambda *_: None))


SCRIPT = {"title": "Why your keyboard is not ABC", "sentences": [
    {"text": "Your keyboard was built to slow you."},
    {"text": "In 1873 typewriter arms kept jamming."},
    {"text": "Sholes spread common letter pairs apart."},
    {"text": "That layout became QWERTY on every keyboard."},
    {"text": "Your keyboard still carries that 1873 fix."}]}


class HookPassTest(unittest.TestCase):
    def test_hook_may_only_reuse_numbers_and_subject_of_the_script(self):
        self.assertTrue(script_gen.hook_ok_for("This 1873 keyboard trick still rules", SCRIPT, ""))
        self.assertFalse(script_gen.hook_ok_for("This 1901 keyboard trick still rules", SCRIPT, ""))
        self.assertFalse(script_gen.hook_ok_for("Did you know about this keyboard", SCRIPT, ""))
        self.assertFalse(script_gen.hook_ok_for("Nobody expected what happened next here", SCRIPT, ""))
        self.assertFalse(script_gen.hook_ok_for("Keyboard", SCRIPT, ""))

    def test_hook_pass_keeps_writer_hook_when_no_candidate_is_valid(self):
        cfg = {"content_strategy": {"hook_candidates": 10}}
        with patch.object(script_gen, "gemini_json", return_value={"hooks": [{"text": "Did you know this", "mechanism": "x"}]}):
            out = script_gen.hook_pass(cfg, {"title": "QWERTY", "text": ""}, dict(SCRIPT), 90)
        self.assertEqual(out["sentences"][0]["text"], SCRIPT["sentences"][0]["text"])
        self.assertEqual(len(out["hook_candidates"]), 2)

    def test_hook_pass_takes_first_valid_candidate_that_scores_as_well(self):
        cfg = {"content_strategy": {}}
        hooks = {"hooks": [{"text": "A 1901 keyboard secret", "mechanism": "proof first"},
                           {"text": "Your keyboard hides an 1873 fix", "mechanism": "curiosity gap"}]}
        with patch.object(script_gen, "gemini_json", return_value=hooks), \
             patch.object(script_gen, "validate_script", return_value=[]), \
             patch.object(script_gen, "quality_score", return_value=(95, [])):
            out = script_gen.hook_pass(cfg, {"title": "QWERTY", "text": ""}, dict(SCRIPT), 90)
        self.assertEqual(out["sentences"][0]["text"], "Your keyboard hides an 1873 fix")
        self.assertEqual(out["hook_type"], "curiosity gap")
        self.assertEqual(out["hook_origin"], "hook pass")
        self.assertEqual(out["sentences"][1:], SCRIPT["sentences"][1:])

    def test_hook_pass_off_or_gemini_down_leaves_script(self):
        self.assertIs(script_gen.hook_pass({"content_strategy": {"hook_pass": False}}, {}, SCRIPT, 90), SCRIPT)
        with patch.object(script_gen, "gemini_json", side_effect=RuntimeError("down")):
            self.assertIs(script_gen.hook_pass({}, {"title": "t", "text": ""}, SCRIPT, 90), SCRIPT)


if __name__ == "__main__":
    unittest.main()
