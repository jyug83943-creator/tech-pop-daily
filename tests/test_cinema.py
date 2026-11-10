import json
import unittest
import copy
from unittest.mock import patch

from src import cinema


class CinemaStoryTests(unittest.TestCase):
    def stories(self):
        return [d.name for d in sorted(cinema.CINEMA.iterdir()) if (d / "story.json").exists()]

    def test_every_story_validates(self):
        self.assertTrue(self.stories())
        for slug in self.stories():
            with self.subTest(slug=slug):
                cinema.load_story(slug)  # raises with every problem listed

    def test_every_story_credits_sources_and_photos(self):
        for slug in self.stories():
            story = cinema.load_story(slug)
            photos = [i for i in story["items"].values() if i["kind"] == "photo"]
            self.assertGreaterEqual(len(story["credits"]), len(photos), slug)
            self.assertTrue(all(s["url"].startswith("https://") for s in story["sources"]))

    def test_one_hero_per_line_and_no_repeated_on_screen_text(self):
        for slug in self.stories():
            story = cinema.load_story(slug)
            texts = [c["text"] for b in story["beats"] for c in b.get("cues", []) if c.get("text")]
            self.assertEqual(len(texts), len(set(texts)), f"{slug}: on-screen phrase repeated")
            for b in story["beats"]:
                self.assertIn("focus", b)

    def test_validate_reports_bad_anchor(self):
        story = json.loads((cinema.story_dir(self.stories()[0]) / "story.json").read_text(encoding="utf-8"))
        story["beats"][0]["cues"] = [{"do": "circle", "item": "logbook", "rect": "moth", "at": "zebra"}]
        with self.assertRaises(ValueError) as e:
            cinema.validate(story, self.stories()[0])
        self.assertIn("zebra", str(e.exception))


class CinemaTimelineTests(unittest.TestCase):
    def fake_voice(self, story):
        t, beats = 0.7, []
        for b in story["beats"]:
            words, w0 = [], t
            for tok in b["text"].split():
                words.append({"text": tok, "start": w0, "end": w0 + 0.3})
                w0 += 0.32
            beats.append({"a": t, "b": w0, "words": words})
            t = w0 + 0.42
        return {"beats": beats, "duration": t + 4}

    def test_cues_land_on_their_word_and_parts_split(self):
        story = cinema.load_story("bug-1947")
        vo = self.fake_voice(story)
        beats, items = cinema.build_timeline(story, vo)
        stamp = next(c for b in beats for c in b["cues"] if c["do"] == "stamp")
        words = vo["beats"][1]["words"]
        self.assertAlmostEqual(stamp["t"], next(w["start"] for w in words if w["text"].startswith("wrong")))
        self.assertTrue(all("end" in c for b in beats for c in b["cues"]))
        parts = cinema.parts_of(beats)
        self.assertEqual(len(parts), len(story["parts"]))
        for pb in parts:
            t0, dur = cinema.short_window(pb)
            self.assertLess(dur, 180, "Shorts must stay under 3 minutes")
            self.assertLessEqual(t0, pb[0]["a"])

    def test_short_spec_carries_whole_film_cues(self):
        story = cinema.load_story("bug-1947")
        beats, items = cinema.build_timeline(story, self.fake_voice(story))
        pb = cinema.parts_of(beats)[1]
        t0, dur = cinema.short_window(pb)
        spec = cinema.spec_for(story, pb, items, cinema.SHORT_SIZE, t0, dur, {}, "hold", beats)
        self.assertEqual(len(spec["cues"]), sum(len(b["cues"]) for b in beats))
        self.assertEqual(spec["frames"], round(dur * cinema.FPS))

    def test_metadata_has_chapters_disclosure_and_film_link(self):
        story = cinema.load_story("bug-1947")
        beats, _ = cinema.build_timeline(story, self.fake_voice(story))
        cfg = cinema.load_config()
        film = cinema.metadata(story, beats, cfg, "film")
        self.assertIn("0:00 ", film["description"])
        self.assertIn("AI-generated voice", film["description"])
        short = cinema.metadata(story, beats, cfg, "short", 1, "https://youtu.be/x")
        self.assertIn("Full film: https://youtu.be/x", short["description"])
        self.assertLessEqual(len(short["title"]), 100)


class CinemaUploadTests(unittest.TestCase):
    def test_successful_ids_survive_failure_and_uncertain_upload_is_not_retried(self):
        from src import upload
        story = cinema.load_story("bug-1947")
        beats, _ = cinema.build_timeline(story, CinemaTimelineTests().fake_voice(story))
        hist = {"cinema": []}
        saved = []
        with (patch.object(cinema, "load_history", return_value=hist),
              patch.object(cinema, "save_history", side_effect=lambda h: saved.append(copy.deepcopy(h))),
              patch.object(upload, "credentials_present", return_value=True),
              patch.object(upload, "set_thumbnail"),
              patch.object(upload, "upload_video", side_effect=["film-id", "short-id", RuntimeError("timeout")]) as publish):
            outputs = {"film": "film.mp4", "thumb": "cover.jpg", "shorts": ["1.mp4", "2.mp4", "3.mp4"]}
            with self.assertRaisesRegex(RuntimeError, "timeout"):
                cinema.upload_all("bug-1947", story, beats, outputs, cinema.load_config())
            self.assertEqual(saved[-1]["cinema"][0]["film_id"], "film-id")
            self.assertEqual(saved[-1]["cinema"][0]["shorts"][0]["id"], "short-id")
            self.assertEqual(saved[-1]["cinema"][0]["pending_upload"], "short2")
            with self.assertRaisesRegex(RuntimeError, "Uncertain cinema upload"):
                cinema.upload_all("bug-1947", story, beats, outputs, cinema.load_config())
            self.assertEqual(publish.call_count, 3)

    def test_resume_skips_recorded_ids_and_completes_once(self):
        from src import upload
        story = cinema.load_story("bug-1947")
        beats, _ = cinema.build_timeline(story, CinemaTimelineTests().fake_voice(story))
        hist = {"cinema": [{"slug": "bug-1947", "film_id": "film-id", "shorts": [{"part": 1, "id": "one"}]}]}
        with (patch.object(cinema, "load_history", return_value=hist),
              patch.object(cinema, "save_history"), patch.object(upload, "credentials_present", return_value=True),
              patch.object(upload, "set_thumbnail"), patch.object(upload, "upload_video", side_effect=["two", "three"]) as publish):
            outputs = {"film": "film.mp4", "thumb": "cover.jpg", "shorts": ["1.mp4", "2.mp4", "3.mp4"]}
            record = cinema.upload_all("bug-1947", story, beats, outputs, cinema.load_config())
            self.assertTrue(record["complete"])
            self.assertEqual(publish.call_count, 2)
            self.assertEqual(len(hist["cinema"]), 1)
            cinema.upload_all("bug-1947", story, beats, outputs, cinema.load_config())
            self.assertEqual(publish.call_count, 2)

    def test_slug_cannot_escape_story_directory(self):
        for slug in ("../secrets", "bug\nslug=x", "$(whoami)", "/tmp"):
            with self.assertRaises(ValueError):
                cinema.story_dir(slug)


if __name__ == "__main__":
    unittest.main()
