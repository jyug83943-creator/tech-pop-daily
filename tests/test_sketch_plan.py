"""Sketch video planner: try every niche first, then give more slots to the niches that get views."""
import collections
import unittest

from src import sketch_plan

NICHES = ("tech_news", "ipl", "money_explained", "systems_explained", "life_stories")


def film(niche, n, views=None):
    rec = {"name": f"{niche}-{n}", "niche": niche, "film_id": f"id-{niche}-{n}", "date": "2026-11-01"}
    if views is not None:
        rec["stats"] = {"views": views, "at": 0}
    return rec


class NicheFileTests(unittest.TestCase):
    def test_niches_file_covers_all_domains(self):
        niches = sketch_plan.load_niches()
        self.assertEqual(tuple(niches), NICHES)
        for key, n in niches.items():
            self.assertTrue(n["label"] and n["angle"] and n["rules"], key)
            self.assertGreaterEqual(len(n["topics"]), 5, key)
            self.assertTrue(all(t["title"] and t["angle"] for t in n["topics"]), key)


class NextNicheTests(unittest.TestCase):
    def test_every_domain_gets_tried_first(self):
        self.assertEqual(sketch_plan.next_niche({}), "tech_news")
        hist = {"films": [film("tech_news", i) for i in range(2)] + [film("ipl", i) for i in range(2)] + [film("life_stories", 0)]}
        self.assertEqual(sketch_plan.next_niche(hist), "money_explained")

    def test_unposted_and_other_films_do_not_count(self):
        hist = {"films": [{"name": "tale", "film_id": "x", "date": "2026-11-01"},
                          {"name": "draft", "niche": "tech_news", "date": "2026-11-01"}]}
        self.assertEqual(sketch_plan.next_niche(hist), "tech_news")

    def test_winning_domain_gets_more_slots(self):
        films = [film(n, i, 10000 if n == "ipl" else 1000) for n in NICHES for i in range(3)]
        picks = collections.Counter(sketch_plan.next_niche({"films": films}, seed=s, now=1.9e9) for s in range(300))
        self.assertEqual(picks.most_common(1)[0][0], "ipl")
        self.assertGreater(picks["ipl"], 1.5 * picks["tech_news"])  # learn caps a weight at 2.0, so about 2x


class PlanTests(unittest.TestCase):
    def test_plan_lists_distinct_unused_topics(self):
        niches = sketch_plan.load_niches()
        used = niches["tech_news"]["topics"][0]["title"]
        rows = sketch_plan.plan({"films": [dict(film("tech_news", 0), topic=used)]}, n=6)
        self.assertEqual(len(rows), 6)
        self.assertEqual(len({r["title"] for r in rows}), 6)
        self.assertNotIn(used, [r["title"] for r in rows])
        self.assertEqual(rows[0]["niche"], "ipl")  # tech_news already has one; every niche gets a turn

    def test_refresh_copies_stats_to_films(self):
        class Call:
            def __init__(self, ids): self.ids = ids
            def execute(self): return {"items": [{"id": i, "statistics": {"viewCount": "42"}} for i in self.ids.split(",")]}

        class Videos:
            def list(self, part, id): return Call(id)

        class Client:
            def videos(self): return Videos()

        hist = {"films": [film("ipl", 0), {"name": "tale", "film_id": "t1", "date": "2026-11-01"}, film("ipl", 1) | {"film_id": None}]}
        self.assertEqual(sketch_plan.refresh(hist, Client(), now=1.9e9), 1)
        self.assertEqual(hist["films"][0]["stats"]["views"], 42)
        self.assertNotIn("stats", hist["films"][1])  # only sketch films with a niche


if __name__ == "__main__":
    unittest.main()
