import unittest

from src import ideas
from src.common import load_config


class IdeaCoverageTests(unittest.TestCase):
    def test_every_active_category_has_multiple_reachable_unused_ideas(self):
        cfg = load_config()
        for category in cfg["categories"]:
            with self.subTest(category=category["name"]):
                leads = ideas.leads_for(category["name"], set(), n=100)
                self.assertGreaterEqual(len(leads), 4)
                used = {lead["article"].upper() for lead in leads}
                self.assertEqual(ideas.leads_for(category["name"], used, n=100), [])
        names = [i["article"].lower() for i in ideas.load_bank()]
        self.assertEqual(len(names), len(set(names)))
        for idea in ideas.load_bank():
            self.assertTrue(any(idea["category"].lower() in c["name"].lower() for c in cfg["categories"]), idea["article"])
