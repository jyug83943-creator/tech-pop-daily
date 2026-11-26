"""Cliffhanger endings, title variants, tiered tags and long-form open-loop checks (all offline)."""
import json
import unittest
from unittest import mock

from src import cinema, episodes, shorts_playbook as sp, upload

CFG = {"channel": {"name": "Tech Pop Daily", "handle": "@TechPopDaily"},
       "content_strategy": {"series": "the hidden history of everyday tech"},
       "upload": {"extra_hashtags": ["#shorts", "#techhistory"]}}


def script(lines, **extra):
    return dict({"sentences": [{"text": t} for t in lines]}, **extra)


class CliffhangerTest(unittest.TestCase):
    def test_question_in_last_two_lines_counts(self):
        self.assertTrue(sp.ending_is_cliffhanger(["The moth was real.", "So why does Hopper get the credit?",
                                                 "Part 2 drops in 2 days."]))

    def test_turn_phrase_counts(self):
        self.assertTrue(sp.ending_is_cliffhanger(["That settles it, right. Not quite."]))

    def test_resolved_ending_is_not_a_cliffhanger(self):
        self.assertFalse(sp.ending_is_cliffhanger(["The answer was the relay.", "Next time, thank the relay."]))
        self.assertFalse(sp.ending_is_cliffhanger([]))

    def test_final_part_detection(self):
        self.assertTrue(sp.is_final_part({}))
        self.assertTrue(sp.is_final_part({"episode": {"part": 2, "total_parts": 2}}))
        self.assertFalse(sp.is_final_part({"episode": {"part": 1, "total_parts": 2}}))

    def test_predict_swaps_loop_note_for_cliffhanger_note_on_open_parts(self):
        s = script(["Grace Hopper did not find it.", "Her team did, in 1947.", "The answer was the relay."],
                   title="Who Found The First Bug", description="Who found the first bug.",
                   episode={"part": 1, "total_parts": 2})
        check = sp.predict(s, [2.0, 2.0, 2.0], 6.0)
        self.assertEqual(check["status"], "PASS", "a weak cliffhanger is advice, it must not block upload")
        self.assertTrue(any("part 2" in n for n in check["notes"]))
        self.assertFalse(any("replay" in n for n in check["notes"]))

    def test_build_series_retries_a_part_that_resolves_its_ending(self):
        flat = {"sentences": [{"text": "The relay held the moth."}, {"text": "That is the answer."}],
                "title": "First Bug", "label": "BUG"}
        hook = {"sentences": [{"text": "The relay held the moth."}, {"text": "So who made it famous?"}],
                "title": "First Bug", "label": "BUG"}
        last = {"sentences": [{"text": "Hopper told the story."}, {"text": "The moth still sits there."}],
                "title": "First Bug", "label": "BUG"}
        writes = iter([flat, hook, last])
        teasers = []

        def fake_try(cfg, art, cat, fmt, teaser):
            teasers.append(teaser)
            return json.loads(json.dumps(next(writes)))

        cfg = {"episodes": {"parts": 2, "gap_days": 2}}
        base = {"topic": "Bug", "label": "BUG", "wiki_title": "Bug"}
        plan = {"episodes": [{"angle": "the moth", "payoff": "relay 70"}, {"angle": "Hopper", "payoff": "fame"}]}
        with mock.patch.object(episodes.script_gen, "online_script", return_value=base), \
             mock.patch.object(episodes.script_gen, "wiki_article", return_value={"title": "Bug", "url": "u", "text": "t"}), \
             mock.patch.object(episodes.script_gen, "gemini_json", return_value=plan), \
             mock.patch.object(episodes.script_gen, "_try_write", side_effect=fake_try), \
             mock.patch.object(episodes.script_gen, "_finish", side_effect=lambda d, *a: d):
            active, _ = episodes.build_series(cfg, {"videos": []})
        self.assertIsNotNone(active)
        self.assertEqual(len(teasers), 3)
        self.assertIn("ENDED WITHOUT AN OPEN QUESTION", teasers[1])
        self.assertTrue(active["parts"][0]["script"]["sentences"][-1]["text"].endswith("?"))


class TitleVariantTest(unittest.TestCase):
    def base(self, title, variants):
        return script(["The Harvard Mark II stopped in 1947.", "A moth sat in relay 70."],
                      title=title, title_variants=variants, description="")

    VARIANTS = [{"style": "curiosity gap", "title": "What Stopped The Harvard Mark II"},
                {"style": "high stakes", "title": "A Moth Stopped A 1947 Computer"},
                {"style": "contrarian", "title": "The First Bug Was Not A Moth"}]

    def test_picks_a_valid_title_and_stores_two_others(self):
        s = sp.choose_title(self.base("The Moth In Relay 70", [dict(v) for v in self.VARIANTS]))
        valid = {"The Moth In Relay 70"} | {v["title"] for v in self.VARIANTS}
        self.assertIn(s["title"], valid)
        self.assertEqual(len(s["title_alternatives"]), 2)
        self.assertNotIn(s["title"], [a["title"] for a in s["title_alternatives"]])
        self.assertNotIn("title_variants", s)

    def test_pick_is_stable_for_the_same_draft(self):
        picks = {sp.choose_title(self.base("The Moth In Relay 70", [dict(v) for v in self.VARIANTS]))["title"]
                 for _ in range(5)}
        self.assertEqual(len(picks), 1)

    def test_learned_weights_steer_the_style(self):
        weights = {"main": 0.0, "curiosity gap": 0.0, "high stakes": 0.0, "contrarian": 1.0}
        s = sp.choose_title(self.base("The Moth In Relay 70", [dict(v) for v in self.VARIANTS]), weights)
        self.assertEqual(s["title_style"], "contrarian")

    def test_main_title_has_double_weight_without_data(self):
        def name(i):
            return f"The Moth In Relay 70 {chr(65 + i % 26)}{chr(65 + i // 26)}"  # no new digits: stays grounded
        wins = sum(sp.choose_title(self.base(name(i), [dict(v) for v in self.VARIANTS])
                                   )["title_style"] == "main" for i in range(200))
        self.assertTrue(60 <= wins <= 110, wins)  # expected 2/5 of 200 = 80

    def test_falls_back_to_variant_when_main_title_too_long(self):
        s = sp.choose_title(self.base("The Moth That Stopped A Giant Harvard Computer Forever", [
            {"style": "curiosity gap", "title": "What Stopped The Harvard Mark II"}]))
        self.assertEqual(s["title"], "What Stopped The Harvard Mark II")
        self.assertEqual(s["title_style"], "curiosity gap")

    def test_rejects_variant_with_number_not_in_narration(self):
        s = sp.choose_title(self.base("The Moth In Relay 70", [
            {"style": "high stakes", "title": "A Moth Cost Harvard 5000 Hours"}]))
        self.assertEqual(s["title_alternatives"], [])

    def test_no_variants_is_a_no_op(self):
        s = sp.choose_title(script(["Relay 70 held a moth."], title="The Moth In Relay 70"))
        self.assertEqual(s["title"], "The Moth In Relay 70")
        self.assertEqual(s["title_alternatives"], [])

    def test_schema_and_prompt_ask_for_three_styles(self):
        from src import script_gen
        self.assertIn("title_variants", script_gen.SCRIPT_SCHEMA["properties"])
        block = sp.prompt_block(sp.HOOK_TYPES[0])
        for style in sp.TITLE_STYLES:
            self.assertIn(style, block)


class ViewerOutcomeTest(unittest.TestCase):
    def test_six_outcomes_stable_pick(self):
        self.assertEqual(len(sp.VIEWER_OUTCOMES), 6)
        self.assertEqual(sp.viewer_outcome("Mouse"), sp.viewer_outcome("Mouse"))
        names = {sp.viewer_outcome(f"t{i}")["name"] for i in range(200)}
        self.assertEqual(names, {o["name"] for o in sp.VIEWER_OUTCOMES})

    def test_weights_tilt_pick(self):
        heavy = {"mitigate risk": 50.0}
        picks = [sp.viewer_outcome(f"s{i}", heavy)["name"] for i in range(300)]
        self.assertGreater(picks.count("mitigate risk"), 150)

    def test_block_names_outcome_and_guard(self):
        o = sp.VIEWER_OUTCOMES[0]
        block = sp.outcome_block(o)
        self.assertIn(o["name"], block)
        self.assertIn(o["guard"], block)

    def test_presenter_prompts_carry_lens(self):
        from src.presenter import writer
        o = sp.VIEWER_OUTCOMES[5]
        for long in (False, True):
            self.assertIn(o["angle"], writer._prompt("knowledge", "x", long, "", [], o))
        self.assertIn("OLD WAY vs NEW WAY", writer._prompt("knowledge", "x", True, "", [], o))


class TieredTagTest(unittest.TestCase):
    s = {"topic": "Harvard Mark II — Part 1", "title": "The Moth In Relay 70", "description": "",
         "tags": ["harvard mark ii", "computer bug", "moth", "relay", "grace hopper"], "sentences": []}

    def test_tiers_are_ordered_and_disjoint(self):
        tiers = sp.keyword_tiers(self.s, CFG)
        self.assertEqual(tiers["long_tail"][0], "harvard mark ii")
        self.assertIn("computer bug", tiers["long_tail"])
        self.assertEqual(tiers["niche"], ["moth", "relay"])
        self.assertIn("tech history", tiers["head"])
        self.assertIn("tech pop daily", tiers["branded"])
        flat = [t for tier in tiers.values() for t in tier]
        self.assertEqual(len(flat), len(set(flat)))

    def test_tag_list_respects_youtube_budget_with_quotes(self):
        many = dict(self.s, tags=[f"long tail tag number {i}" for i in range(60)])
        tags = sp.tag_list(sp.keyword_tiers(many, CFG))
        used = sum(len(t) + (2 if " " in t else 0) for t in tags) + len(tags) - 1
        self.assertLessEqual(used, sp.TAGS_CHARS_MAX)
        self.assertIn("tech history", tags, "head tier survives a long long-tail list")
        self.assertIn("tech pop daily", tags, "branded tier survives a long long-tail list")

    def test_hashtags_mix_broad_niche_branded(self):
        line = sp.hashtag_line(CFG["upload"]["extra_hashtags"], self.s["tags"])
        self.assertEqual(line.split(), ["#shorts", "#harvardmarkii", "#techhistory"])

    def test_upload_metadata_uses_tiers_and_keeps_alternatives(self):
        cfg = dict(CFG, upload=dict(CFG["upload"]), affiliate={})
        meta = upload.build_metadata(dict(self.s, title_alternatives=[{"style": "contrarian", "title": "x"}]), cfg, [])
        self.assertEqual(meta["tags"][0], "harvard mark ii")
        self.assertIn("long_tail", meta["keyword_cluster"])
        self.assertEqual(meta["title_alternatives"][0]["style"], "contrarian")


class OpenLoopTest(unittest.TestCase):
    def test_finds_stretch_without_a_new_question(self):
        lines = [(0, "Why did the machine stop?"), (30, "It was a moth."), (60, "But the word was older."),
                 (100, "Edison used it."), (140, "Asimov did too."), (200, "That is the end.")]
        gaps = sp.open_loop_gaps(lines, total=210, max_gap=90)
        self.assertEqual([(g["from"], g["to"]) for g in gaps], [(60, 210)])

    def test_short_film_has_no_gaps(self):
        self.assertEqual(sp.open_loop_gaps([(0, "A line."), (40, "Another.")], total=60), [])

    def test_cinema_story_parts_end_on_cliffhangers(self):
        story = cinema.load_story("bug-1947")
        beats, t = [], 0.0
        for b in story["beats"]:
            beats.append({"a": t, "b": t + 4, "part": b["part"], "text": b["text"]})
            t += 4.5
        self.assertEqual(cinema.retention_notes(beats, t), [])

    def test_film_notes_use_frame_times(self):
        from src import film
        spec = {"scenes": [{"beats": [{"a": 0, "text": "Who stole the acorn?"},
                                      {"a": 40 * film.FPS, "text": "Fox did."}]},
                           {"beats": [{"a": 150 * film.FPS, "text": "The end."}]}]}
        notes = film.open_loop_notes(spec, 160)
        self.assertEqual(len(notes), 1)
        self.assertIn("from 0s to 160s", notes[0])

    def test_cinema_flags_resolved_part_ending(self):
        beats = [{"a": 0, "b": 4, "part": 0, "text": "Why did it stop?"},
                 {"a": 5, "b": 9, "part": 0, "text": "A moth did it."},
                 {"a": 10, "b": 14, "part": 1, "text": "The end."}]
        notes = cinema.retention_notes(beats, 15)
        self.assertTrue(any("part 1" in n for n in notes))


if __name__ == "__main__":
    unittest.main()
