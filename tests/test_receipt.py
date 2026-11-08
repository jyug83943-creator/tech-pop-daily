import unittest

from src import shorts_playbook as sp


def sents(*texts):
    return [{"text": t} for t in texts]


class ReceiptTests(unittest.TestCase):
    def test_number_counts(self):
        self.assertTrue(sp.has_receipt(sents("A box moved the cursor.", "It was built in 1964.")))

    def test_proper_name_counts(self):
        self.assertFalse(sp.has_receipt(sents("Engelbart carved it from wood.")))  # first word is skipped
        self.assertTrue(sp.has_receipt(sents("A wooden box moved Engelbart's cursor.")))

    def test_vague_opening_has_no_receipt(self):
        self.assertFalse(sp.has_receipt(sents("A strange box moved the cursor.", "It looked odd.", "People liked it.")))

    def test_receipt_after_third_sentence_ignored(self):
        self.assertFalse(sp.has_receipt(sents("A box moved it.", "It looked odd.", "People liked it.", "It was 1964.")))

    def test_predict_adds_note_not_risk(self):
        script = {"title": "Wooden mouse origin story", "description": "Wooden mouse facts.",
                  "sentences": sents("A strange box moved it.", "It looked odd.", "People liked it.")}
        out = sp.predict(script, [2.0, 3.0, 3.0], 8.0)
        self.assertTrue(any("checkable anchor" in n for n in out["notes"]))
        self.assertFalse(any("anchor" in r for r in out["risks"]))


if __name__ == "__main__":
    unittest.main()
