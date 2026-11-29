import unittest

from src import captions, hindi, tts

ORIGINAL = {"sentences": [{"text": "Neil Papworth sent it in December 1992."}, {"text": "It had 15 letters."}]}


class HindiEditionTests(unittest.TestCase):
    def test_check_accepts_faithful_translation(self):
        out = {"sentences": ["Neil Papworth ने इसे December 1992 में भेजा।", "इसमें 15 letters थे।"]}
        self.assertEqual(hindi.check(ORIGINAL, out), [])

    def test_check_rejects_changed_numbers_and_latin_only(self):
        out = {"sentences": ["Neil Papworth sent it in December 1993.", "इसमें 15 letters थे।"]}
        problems = hindi.check(ORIGINAL, out)
        self.assertTrue(any("no Devanagari" in p for p in problems))
        self.assertTrue(any("1992" in p for p in problems))
        self.assertTrue(any("1993" in p for p in problems))

    def test_check_rejects_sentence_count_change(self):
        self.assertIn("sentence count changed", hindi.check(ORIGINAL, {"sentences": ["यह एक वाक्य है।"]}))

    def test_apply_voice_does_not_touch_original_config(self):
        cfg = {"voice": {"engine": "kokoro", "profiles": [{"name": "x"}]}, "upload": {"language": "en", "extra_hashtags": ["#shorts"]}}
        out = hindi.apply_voice(cfg)
        self.assertEqual(out["voice"]["lang"], "hi")
        self.assertEqual(out["voice"]["engine"], "edge")
        self.assertEqual(out["upload"]["language"], "hi")
        self.assertIn("#hinglish", out["upload"]["extra_hashtags"])
        self.assertEqual(cfg["voice"]["engine"], "kokoro")
        self.assertEqual(cfg["upload"]["language"], "en")

    def test_hindi_voice_keeps_digits(self):
        self.assertEqual(tts.spoken("December 1992 में", "hi"), "December 1992 में")
        self.assertIn("nineteen", tts.spoken("1992"))

    def test_caption_fonts_split_by_script(self):
        text = captions._mixed_fonts("December 1992 में", "Noto Sans Devanagari Bold")
        self.assertIn("\\fnPoppins ExtraBold}December 1992 ", text)
        self.assertIn("\\fnNoto Sans Devanagari Bold}में", text)


if __name__ == "__main__":
    unittest.main()
