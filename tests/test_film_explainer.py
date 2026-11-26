"""Explainer format: narrated, source-backed what-if / myth-check films in the PlainPaisa-inspired look."""
import copy
import unittest

from src import film


def explainer():
    return film.load_story("xerox-parc-what-if")


def voices(s):
    d = {"title": 1.5, "moral": 4.0}
    for i, sc in enumerate(s["scenes"]):
        for j, _ in enumerate(sc["beats"]):
            d[f"s{i}b{j}"] = 3.0
    return {"durations": d, "files": {}}


class ExplainerStoryTests(unittest.TestCase):
    def test_bundled_explainer_is_valid_and_picks_its_look(self):
        s = explainer()
        self.assertTrue(film.is_explainer(s))
        self.assertEqual(film.look_for(s), "explainer")
        self.assertEqual(film.look_for(s, "flat"), "flat")  # the command line still wins
        self.assertEqual(film.look_for(film.load_story("clocktower-bo")), film.DEFAULT_LOOK)

    def test_explainers_stay_out_of_the_weekly_tale_queue(self):
        names = {p.stem for p, _ in film.list_stories()}
        self.assertNotIn("xerox-parc-what-if", names)

    def test_explainer_needs_sources_and_no_quoted_people(self):
        s = copy.deepcopy(explainer())
        s["sources"] = [{"title": "no link", "url": "ftp://x"}]
        s["scenes"][2]["beats"][0]["who"] = "visitor"
        with self.assertRaises(ValueError) as ctx:
            film.validate(s)
        self.assertIn("needs sources", str(ctx.exception))
        self.assertIn("narrator-only", str(ctx.exception))

    def test_cards_are_checked(self):
        s = copy.deepcopy(explainer())
        s["scenes"][0]["tag"] = "RUMOUR"
        s["scenes"][0]["place"] = "X" * 41
        s["scenes"][0]["beats"][0]["verdict"] = "SORT OF"
        s["scenes"][0]["beats"][1]["stat"] = {"value": "12345678901"}
        with self.assertRaises(ValueError) as ctx:
            film.validate(s)
        for fragment in ("tag must be", "place must be", "verdict must be", "stat must be"):
            self.assertIn(fragment, str(ctx.exception))


class ExplainerTimelineTests(unittest.TestCase):
    def test_cards_reach_the_spec_and_the_ending_is_the_answer(self):
        s = explainer()
        spec, _, _ = film.build_timeline(s, voices(s))
        self.assertEqual(spec["moral"]["label"], "THE ANSWER")
        self.assertEqual(spec["title"]["series"], film.EXPLAINER_SERIES)
        self.assertEqual(spec["scenes"][0]["era"], "1973")
        self.assertEqual(spec["scenes"][-1]["tag"], "SPECULATION")
        beats = [b for sc in spec["scenes"] for b in sc["beats"]]
        self.assertTrue(any(b.get("verdict") == "FALSE" for b in beats))
        self.assertTrue(any(b.get("stat", {}).get("value") == "$2,495" for b in beats))
        self.assertTrue(film._ending_line(s).startswith("So, the answer."))

    def test_metadata_lists_chapters_numbers_and_sources(self):
        s = explainer()
        spec, _, total = film.build_timeline(s, voices(s))
        meta = film.metadata(s, spec, total)
        self.assertEqual(meta["title"], s["title"])
        for part in ("CHAPTERS", "KEY NUMBERS", "SOURCES", "$16,595", s["sources"][0]["url"], "AI-generated"):
            self.assertIn(part, meta["description"])
        self.assertEqual(meta["pinned_comment"], s["question"])
        self.assertNotIn("moral story", meta["tags"])

    def test_tales_keep_the_moral_ending(self):
        s = film.load_story("clocktower-bo")
        spec, _, _ = film.build_timeline(s, voices(s))
        self.assertEqual(spec["moral"]["label"], "THE MORAL")
        self.assertTrue(film._ending_line(s).startswith("The moral of the story."))

    def test_explainer_ships_the_flat_engine_with_its_card_layer(self):
        files = {name: src for src, name in film.engine_sources("explainer")}
        self.assertEqual(files["main.js"], film.KIT / "film/main.js")
        self.assertTrue(files["explainer.js"].exists())
        spec, _, _ = film.build_timeline(explainer(), voices(explainer()))
        self.assertNotEqual(film.engine_hash(spec, "explainer"), film.engine_hash(spec, "flat"))


if __name__ == "__main__":
    unittest.main()
