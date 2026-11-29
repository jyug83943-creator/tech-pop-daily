import copy
import unittest

from src import serial


def bible(parts=4):
    return {
        "title": "The Vanished Log", "genre": "tech_mystery", "logline": "A server log vanishes. So does its keeper.",
        "parts": parts,
        "secret": {"what": "Nia deleted the log to protect her brother", "who_knows": "Nia", "who_hides": "Nia",
                   "why": "her brother wrote the bug", "reveal_part": parts},
        "twists": [
            {"reveal": "The night guard is Nia's brother", "reveal_part": 2, "setup": "guard hums Nia's song", "setup_part": 1},
            {"reveal": "The log was copied before it was deleted", "reveal_part": 3, "setup": "a second blinking drive", "setup_part": 2},
        ],
        "characters": [
            {"name": "Nia", "species": "human", "want": "keep her job", "flaw": "lies to protect", "hides": "she deleted it",
             "voice_style": "clipped", "arc": ["guarded", "cornered", "cracking", "honest"][:parts]},
            {"name": "Bolt", "species": "robot", "want": "find the truth", "flaw": "trusts data only", "hides": "nothing",
             "voice_style": "flat", "arc": ["cold", "curious", "doubting", "loyal"][:parts]},
        ],
        "part_plan": [{"part": n, "events": f"part {n} events", "question": f"Who did it in part {n}?",
                       "cliffhanger": "" if n == parts else f"But the drive was still blinking in part {n}?",
                       "cliff_kind": "reveal", "answer_next": "" if n == parts else "it was a copy"}
                      for n in range(1, parts + 1)],
        "ending": "Nia tells the truth and saves her brother's job.",
    }


class BibleTests(unittest.TestCase):
    def test_check_bible_ok(self):
        self.assertEqual(serial.check_bible(bible()), [])

    def test_check_bible_twist_setup_after_reveal(self):
        b = bible()
        b["twists"][0]["setup_part"] = 3
        problems = serial.check_bible(b)
        self.assertEqual(len(problems), 1)
        self.assertIn("night guard", problems[0])

    def test_check_bible_fewer_than_two_twists(self):
        b = bible()
        b["twists"] = b["twists"][:1]
        self.assertTrue(any("twist" in p for p in serial.check_bible(b)))

    def test_check_bible_secret_revealed_too_early(self):
        b = bible()
        b["secret"]["reveal_part"] = 2
        self.assertTrue(any("secret" in p for p in serial.check_bible(b)))

    def test_check_bible_missing_cliffhanger(self):
        b = bible()
        b["part_plan"][1]["cliffhanger"] = ""
        self.assertTrue(any("cliffhanger" in p and "part 2" in p for p in serial.check_bible(b)))

    def test_check_bible_parts_out_of_range(self):
        b = bible()
        b["parts"] = 6
        self.assertTrue(any("parts" in p for p in serial.check_bible(b)))

    def test_check_bible_no_arc_change(self):
        b = bible()
        for c in b["characters"]:
            c["arc"] = ["same"] * 4
        self.assertTrue(any("arc" in p for p in serial.check_bible(b)))

    def test_check_bible_bad_genre(self):
        b = bible()
        b["genre"] = "romance"
        self.assertTrue(any("genre" in p for p in serial.check_bible(b)))

    def test_check_bible_plan_length_must_match_parts(self):
        b = bible()
        b["part_plan"] = b["part_plan"][:3]
        self.assertTrue(any("part_plan" in p for p in serial.check_bible(b)))

    def test_bible_prompt_mentions_rules(self):
        prompt = serial.bible_prompt("drama", "a stranger returns to the village", 4)
        for needle in ("drama", "a stranger returns to the village", "invented", "13+", "4 parts"):
            self.assertIn(needle, prompt)

    def test_ideas_per_genre(self):
        for genre in serial.GENRES:
            self.assertEqual(len(serial.IDEAS[genre]), 10)
            self.assertEqual(len(set(serial.IDEAS[genre])), 10)


if __name__ == "__main__":
    unittest.main()
