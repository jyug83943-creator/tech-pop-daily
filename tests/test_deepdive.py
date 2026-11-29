"""Deep dive: a winning Short becomes a source-checked 3-5 minute explainer story."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from src import deepdive, film, script_gen

ART = {"title": "Computer mouse", "url": "https://en.wikipedia.org/wiki/Computer_mouse",
       "text": "Douglas Engelbart built the first mouse in 1964 with a wooden shell. It had 2 wheels. " * 20}
SHORT = {"topic": "Computer mouse", "title": "The first computer mouse was made of wood #shorts", "video_id": "V0YPJwiNDpg"}


def draft(words=480, scenes=6, extra=""):
    per = max(1, words // (scenes * 4))
    text = " ".join(["mouse"] * (per - 1)) + " 1964" + extra
    return {"title": "Why was the first mouse made of wood?", "logline": "A block of wood changed computing.",
            "answer": "A wooden shell was the cheapest way to test the idea.", "question": "Which old gadget do you miss?",
            "theme": "mouse, history",
            "scenes": [{"label": f"part {i}", "bg": "workshop", "place": "MENLO PARK", "era": "1964",
                        "beats": [{"text": text, "emotion": "thinking"} for _ in range(4)]} for i in range(scenes)]}


class DeepDiveTests(unittest.TestCase):
    def test_winners_skip_finished_and_unmeasured(self):
        h = {"videos": [{"video_id": "a", "stats": {"views": 5}}, {"video_id": "b", "stats": {"views": 50}},
                        {"video_id": "c"}, {"video_id": "d", "stats": {"views": 99}, "lang": "hi"}],
             "deepdives": [{"short_id": "b"}]}
        self.assertEqual([v["video_id"] for v in deepdive.winners(h)], ["a"])

    def test_story_is_valid_narrator_only_and_cites_the_article(self):
        story = deepdive.to_story(draft(), SHORT, ART)
        self.assertEqual(deepdive.problems(story, ART), [])
        self.assertTrue(film.is_explainer(story))
        self.assertEqual(story["sources"], [{"title": "Computer mouse (Wikipedia)", "url": ART["url"]}])
        self.assertEqual(story["short_id"], "V0YPJwiNDpg")

    def test_unknown_number_is_flagged(self):
        story = deepdive.to_story(draft(extra=" 7,000"), SHORT, ART)
        self.assertEqual(deepdive.ungrounded(story, ART["text"]), ["7000"])
        self.assertTrue(any("not in the article" in p for p in deepdive.problems(story, ART)))

    def test_length_bounds(self):
        short = deepdive.problems(deepdive.to_story(draft(words=120), SHORT, ART), ART)
        self.assertTrue(any("words" in p for p in short))

    def test_write_story_retries_with_feedback_then_saves(self):
        calls = []

        def ask(text):
            calls.append(text)
            return draft(words=100) if len(calls) == 1 else draft()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(script_gen, "wiki_article", return_value=ART):
            path = deepdive.write_story(SHORT, {}, ask=ask, folder=Path(tmp))
            self.assertTrue(path.exists())
        self.assertEqual(len(calls), 2)
        self.assertIn("previous draft had these problems", calls[1])

    def test_write_story_gives_up_after_three_bad_drafts(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(script_gen, "wiki_article", return_value=ART):
            with self.assertRaises(ValueError):
                deepdive.write_story(SHORT, {}, ask=lambda t: draft(words=100), folder=Path(tmp))

    def test_link_back_goes_after_the_logline(self):
        meta = deepdive.link_back({"description": "Logline.\n\nCHAPTERS"}, "abc")
        self.assertEqual(meta["description"].split("\n\n")[1], "The 60-second version: https://youtube.com/shorts/abc")
        self.assertEqual(deepdive.link_back({"description": "x"}, None)["description"], "x")


if __name__ == "__main__":
    unittest.main()
