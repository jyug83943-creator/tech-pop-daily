import unittest

from src import shorts_playbook


class KeywordLeadTest(unittest.TestCase):
    def test_prefixes_title_when_keyword_missing(self):
        script = {"title": "ATX Standard Changed Every PC", "description": "A quick look at how motherboards got a shared layout."}
        out = shorts_playbook.ensure_keyword_lead(script)
        self.assertTrue(shorts_playbook.keyword_in_lead({"title": script["title"]}, out))
        self.assertTrue(out.startswith("ATX Standard Changed Every PC."))

    def test_keeps_description_when_keyword_present(self):
        script = {"title": "ATX Standard Changed Every PC", "description": "The ATX standard quietly shaped every desktop you have used."}
        self.assertEqual(shorts_playbook.ensure_keyword_lead(script), script["description"])


if __name__ == "__main__":
    unittest.main()
