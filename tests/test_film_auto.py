import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from src import film


def model_draft():
    s = copy.deepcopy(film.load_story(film.STORIES / "clocktower-bo.json"))
    s["cast"] = [dict(c, id=k) for k, c in s["cast"].items()]
    return s


BIBLE = {"premise": "A clock apprentice bluffs", "characters": [], "narrator_persona": "dry", "running_gag": "the cuckoo",
         "setups_and_payoffs": [], "jokes": ["tick"], "beat_outline": []}


class AutoIdeaTests(unittest.TestCase):
    def test_picks_first_unused_idea(self):
        stories = [(Path("a.json"), {"idea": film.LESSON_IDEAS[0]}), (Path("b.json"), {})]
        with patch.object(film, "list_stories", return_value=stories):
            self.assertEqual(film.auto_idea(), film.LESSON_IDEAS[1])

    def test_cycles_when_every_idea_used(self):
        stories = [(Path(f"{i}.json"), {"idea": idea}) for i, idea in enumerate(film.LESSON_IDEAS)]
        with patch.object(film, "list_stories", return_value=stories):
            self.assertIn(film.auto_idea(), film.LESSON_IDEAS)

    def test_ideas_are_unique(self):
        self.assertEqual(len(film.LESSON_IDEAS), len(set(film.LESSON_IDEAS)))

    def test_next_story_filters_by_length(self):
        stories = [(Path("a.json"), {"name": "a"}), (Path("b.json"), {"name": "b", "length": "long"})]
        with patch.object(film, "list_stories", return_value=stories), patch.object(film, "load_history", return_value={}):
            self.assertEqual(film.next_story("long"), "b")
            self.assertEqual(film.next_story("short"), "a")
            self.assertEqual(film.next_story(), "a")


class WritersRoomTests(unittest.TestCase):
    def run_room(self, scores, second=None):
        prompts = []
        replies = [model_draft()] + ([second] * 3 if second else [model_draft()])

        def ask(prompt):
            prompts.append(prompt)
            return copy.deepcopy(replies.pop(0))
        review = {**{k: scores for k in film.CRITIC_SCORES}, "notes": ["scene 2 beat 1: sharper joke"]}
        with patch.object(film, "GENERATED", Path(tempfile.mkdtemp())):
            path = film.generate_story("x", {}, ask=ask, length="long", room=lambda p: BIBLE, critic=lambda p: review)
            data = json.loads(path.read_text(encoding="utf-8"))
        return prompts, data

    def test_bible_feeds_the_script_and_weak_scores_get_a_punch_up(self):
        prompts, data = self.run_room(5)
        self.assertEqual(len(prompts), 2)
        self.assertIn("the cuckoo", prompts[0])
        self.assertIn("sharper joke", prompts[1])
        self.assertEqual(data["length"], "long")
        self.assertEqual(data["bible"]["running_gag"], "the cuckoo")
        self.assertEqual(data["review"]["scores"]["humor"], 5)

    def test_strong_scores_skip_the_rewrite(self):
        prompts, _ = self.run_room(9)
        self.assertEqual(len(prompts), 1)

    def test_invalid_punch_up_keeps_the_first_draft(self):
        bad = model_draft()
        bad["moral"] = ""
        prompts, data = self.run_room(5, second=bad)
        self.assertTrue(data["moral"])

    def test_long_brief_asks_for_an_episode(self):
        self.assertIn("4-6 minute", film.story_brief("long"))
        self.assertIn("CATCHPHRASE", film.story_brief("short"))

    def test_react_list_becomes_a_map(self):
        d = model_draft()
        sc = d["scenes"][0]
        who = sc["stage"][0]["id"]
        sc["beats"][0]["react"] = [{"id": who, "emotion": "worried"}]
        fixed = film._from_model(d)
        beat = fixed["scenes"][0]["beats"][0]
        if beat.get("who") != who:
            self.assertEqual(beat["react"], {who: "worried"})


if __name__ == "__main__":
    unittest.main()
