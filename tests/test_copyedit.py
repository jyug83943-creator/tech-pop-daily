import unittest

from src import copyedit, script_gen


def script(*texts, topic="QWERTY keyboard"):
    return {"topic": topic, "sentences": [{"text": t} for t in texts]}


class PolishTests(unittest.TestCase):
    def test_removes_filler_and_fixes_article(self):
        self.assertEqual(copyedit.polish("So, it was a really odd box."), "It was an odd box.")

    def test_keeps_negations_numbers_and_idioms(self):
        text = "It did not work in 1968 for the very first time."
        self.assertEqual(copyedit.polish(text), text)

    def test_idempotent(self):
        once = copyedit.polish("It is basically a very old chip in order to run.")
        self.assertEqual(copyedit.polish(once), once)


class LintTests(unittest.TestCase):
    def kinds(self, s):
        return {x["kind"] for x in copyedit.lint(s)}

    def test_flags_cliche_hype_and_vague_hook(self):
        s = script("This is a game-changer.", "It was insane stuff.", "Engineers built it in 1873.")
        self.assertTrue({"cliche", "hype", "vague", "weak-hook"} <= self.kinds(s))

    def test_flags_passive_and_hard_words(self):
        s = script("Typewriters in 1873 changed typing.", "The layout was chosen by engineers.",
                   "Standardization followed quickly.")
        self.assertTrue({"passive", "hard-to-say"} <= self.kinds(s))

    def test_clean_script_scores_full_craft(self):
        s = script("A wooden mouse moved the cursor.", "Doug Engelbart built it in 1964.",
                   "Two wheels tracked each axis.", "Today's mouse still uses that idea.",
                   topic="Computer mouse")
        points, misses = copyedit.craft_score(s, "Computer mouse")
        self.assertEqual((points, misses), (12, []))

    def test_misses_quote_the_offending_sentence(self):
        s = script("This is a game-changer.", "Engineers built it in 1873.", "It shipped in 1874.")
        _, misses = copyedit.craft_score(s)
        self.assertTrue(any("game-changer" in m and "sentence 1" in m for m in misses))


class FlowTests(unittest.TestCase):
    def test_flags_choppy_script(self):
        s = script("Sony designed the 1991 PowerBook.", "Engineers pushed keyboards backward.",
                   "Palm rests appeared.", "Trackballs followed.", "Gadget magazines cheered.",
                   topic="PowerBook 100")
        self.assertIn("choppy", {x["kind"] for x in copyedit.lint(s)})

    def test_connected_script_is_not_choppy(self):
        s = script("Sony designed the 1991 PowerBook.", "It moved the keyboard toward the screen.",
                   "That freed space for palm rests.", "Then trackballs filled the gap.",
                   "But Apple still got the credit.", topic="PowerBook 100")
        self.assertNotIn("choppy", {x["kind"] for x in copyedit.lint(s)})


class ScoreIntegration(unittest.TestCase):
    def test_quality_score_penalises_cliches(self):
        good = {"title": "Why QWERTY keys look scrambled", "label": "QWERTY ORIGIN",
                "sentences": [{"text": "The QWERTY myth has a hole.", "visual": "a", "onscreen": "1873 layout"},
                              {"text": "Sholes sold the patent in 1873.", "visual": "b", "onscreen": ""},
                              {"text": "Remington built the first machines.", "visual": "c", "onscreen": "Remington"},
                              {"text": "Nobody proved the slow-typing story.", "visual": "d", "onscreen": ""},
                              {"text": "Follow for the QWERTY follow-up.", "visual": "e", "onscreen": ""}]}
        bad = {**good, "sentences": [dict(x) for x in good["sentences"]]}
        bad["sentences"][0]["text"] = "This is a game-changer."
        self.assertLess(script_gen.quality_score(bad)[0], script_gen.quality_score(good)[0])


class EditorPassTests(unittest.TestCase):
    ART = {"title": "Computer mouse", "text": "Doug Engelbart built the first wooden mouse in 1964 at the Stanford Research Institute. " * 3}
    CFG = {"channel": {"name": "T"}, "video": {"min_words": 5, "max_words": 80}, "engagement": {"humor": False},
           "content_strategy": {}}

    def draft(self, hook):
        sents = [hook, "Doug Engelbart built it in 1964.", "Two wheels tracked each axis.",
                 "Stanford Research Institute hosted the work.", "The first mouse was made of wood."]
        return {"title": "The wooden mouse from 1964", "label": "WOODEN MOUSE",
                "sentences": [{"text": t, "visual": f"mouse {i}", "emoji": "x", "onscreen": "", "kind": "fact"}
                              for i, t in enumerate(sents)],
                "claims": [{"claim": "a", "evidence": "Doug Engelbart built the first wooden mouse in 1964"},
                           {"claim": "b", "evidence": "at the Stanford Research Institute"}]}

    def run_pass(self, edited):
        orig = script_gen.gemini_json
        script_gen.gemini_json = lambda *a, **k: edited
        try:
            base = script_gen._normalize(self.draft("This is a game-changer."))
            return base, script_gen._editor_pass(self.CFG, self.ART, base, 50, ["x"])
        finally:
            script_gen.gemini_json = orig

    def test_better_valid_edit_replaces_draft(self):
        edited = self.draft("A wooden mouse moved cursors.")
        edited["usable"] = True
        base, (result, score) = self.run_pass(edited)
        self.assertEqual(result["sentences"][0]["text"], "A wooden mouse moved cursors.")
        self.assertGreater(score, 50)

    def test_edit_with_unbacked_claim_is_discarded(self):
        edited = self.draft("A wooden mouse moved cursors.")
        edited["claims"][0]["evidence"] = "invented sentence that is not in the source at all"
        base, (result, score) = self.run_pass(edited)
        self.assertIs(result, base)
        self.assertEqual(score, 50)

    def test_rejected_edit_is_retried_with_the_reason(self):
        bad = self.draft("A wooden mouse")  # 3-word hook fails validation
        good = self.draft("A wooden mouse moved cursors.")
        replies, prompts = [bad, good], []
        orig = script_gen.gemini_json

        def fake(prompt, *a, **k):
            prompts.append(prompt)
            return replies.pop(0)

        script_gen.gemini_json = fake
        try:
            base = script_gen._normalize(self.draft("This is a game-changer."))
            result, score = script_gen._editor_pass(self.CFG, self.ART, base, 50, ["x"])
        finally:
            script_gen.gemini_json = orig
        self.assertEqual(result["sentences"][0]["text"], "A wooden mouse moved cursors.")
        self.assertEqual(len(prompts), 2)
        self.assertIn("PREVIOUS EDIT WAS REJECTED", prompts[1])
        self.assertIn("hook must contain 5-7 words", prompts[1])


class ScriptBibleTests(unittest.TestCase):
    def kinds(self, items):
        return {x["kind"] for x in copyedit.lint({"topic": "Pointing stick", "sentences": items})}

    def test_flat_year_first_hook_is_flagged_but_a_result_hook_is_not(self):
        flat = [{"kind": "fact", "text": "In 1984, researchers timed hand movements."}]
        self.assertIn("flat-hook", self.kinds(flat))
        strong = [{"kind": "fact", "text": "Your laptop's red nub was never a mouse."}]
        self.assertNotIn("flat-hook", self.kinds(strong))

    def test_stock_jokes_and_begging_ctas_are_flagged(self):
        items = [{"kind": "fact", "text": "The pointing stick was never a mouse."},
                 {"kind": "humor", "text": "Talk about a high-stakes race against time!"},
                 {"kind": "cta", "text": "Like if surprised, and subscribe for tech origins!"}]
        self.assertTrue({"stock-joke", "begging-cta"} <= self.kinds(items))

    def test_specific_joke_and_value_promise_pass(self):
        items = [{"kind": "fact", "text": "The pointing stick was never a mouse."},
                 {"kind": "humor", "text": "The nub took a job nobody posted."},
                 {"kind": "cta", "text": "New hidden tech origin every day."}]
        self.assertFalse({"stock-joke", "begging-cta"} & self.kinds(items))

    def test_writer_prompt_carries_the_script_bible(self):
        block = copyedit.prompt_block()
        for needle in ("HOOK = the strangest RESULT", "JOKE =", "CLOSE =", "'comment below'"):
            self.assertIn(needle, block)


if __name__ == "__main__":
    unittest.main()
