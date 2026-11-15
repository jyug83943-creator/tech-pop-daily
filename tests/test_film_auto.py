import unittest
from pathlib import Path
from unittest.mock import patch

from src import film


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


if __name__ == "__main__":
    unittest.main()
