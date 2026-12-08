"""Sketch look: 16:9 hand-drawn explainer videos (tech news, IPL, money, systems, life stories)."""
import copy
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from src import film


class SketchLookTests(unittest.TestCase):
    def test_sketch_is_wide_and_the_rest_stay_vertical(self):
        self.assertEqual(film.frame_size("sketch"), (1920, 1080))
        for look in ("world", "flat", "explainer"):
            self.assertEqual(film.frame_size(look), (1080, 1920))

    def test_sketch_engine_files_exist(self):
        names = {name for src, name in film.engine_sources("sketch") if src.exists()}
        self.assertLessEqual({"index.html", "main.js", "boards.js", "stage.js", "motion.js"}, names)

    def test_a_wide_film_never_makes_vertical_teasers(self):
        self.assertFalse(film.wants_teasers({"length": "long"}, "sketch"))
        self.assertTrue(film.wants_teasers({"length": "long"}, "world"))
        self.assertFalse(film.wants_teasers({}, "world"))


def sketch_story():
    """Three narrated scenes with boards, in the sketch look (no backgrounds needed)."""
    line = "ये एक छोटी सी test line है जो कुछ शब्द लंबी है।"
    def scene(label, board, beats=2):
        return {"label": label, "stage": [{"id": "guide", "slot": "left"}], "board": board,
                "beats": [{"who": "narrator", "text": line, "emotion": "neutral"} for _ in range(beats)]}
    return {"name": "sketch-fixture", "format": "explainer", "look": "sketch", "lang": "hi", "host": "guide",
            "title": "Test title", "logline": "A test logline here.", "moral": "The answer is short.",
            "cast": {"guide": {"name": "Guide", "color": "#c98a1e", "voice": "am_eric", "outfit": {"tunic": "#6f8fa8"}}},
            "narrator": {"voice": "am_michael"}, "sources": [{"title": "Source", "url": "https://example.org"}],
            "scenes": [
                scene("HOW IT WORKS", {"type": "flow", "title": "Auction day", "items": [{"label": "Purse"}, {"label": "Bid"}, {"label": "Sold"}]}),
                scene("THE MONEY", {"type": "bars", "title": "Purse left", "as_of": "8 Dec 2026", "unit": "Cr",
                                    "items": [{"label": "A", "value": 20.5}, {"label": "B", "value": 9}]}),
                scene("THE TEAMS", {"type": "table", "title": "Released", "as_of": "8 Dec 2026", "columns": ["Team", "Player"],
                                    "items": [{"cells": ["A", "X"]}, {"cells": ["B", "Y"]}]}),
            ]}


def voices(s):
    d = {"title": 1.5, "moral": 4.0}
    for i, sc in enumerate(s["scenes"]):
        for j, _ in enumerate(sc["beats"]):
            d[f"s{i}b{j}"] = 3.0
    return {"durations": d, "files": {}}


class SketchBoardTests(unittest.TestCase):
    def test_fixture_is_valid(self):
        film.validate(sketch_story())

    def test_bad_boards_are_rejected(self):
        s = sketch_story()
        s["scenes"][0]["board"]["type"] = "pie"
        s["scenes"][1]["board"] = {"type": "lineup", "title": "XI", "items": [{"label": f"P{i}"} for i in range(13)]}
        s["scenes"][2]["board"]["items"][0]["cells"] = ["only one"]
        del s["scenes"][2]["board"]["as_of"]
        s2 = sketch_story()
        s2["scenes"][0]["board"]["items"][0]["label"] = "X" * 29
        with self.assertRaises(ValueError) as ctx:
            film.validate(s)
        msg = str(ctx.exception)
        self.assertIn("scene 1: board type must be one of", msg)
        self.assertIn("scene 2: board lineup needs 11-12 items", msg)
        self.assertIn("scene 3: board table needs as_of", msg)
        self.assertIn("scene 3: board item 1 needs 2 cells", msg)
        with self.assertRaises(ValueError) as ctx:
            film.validate(s2)
        self.assertIn("scene 1: board item 1 label must be text of at most 28 characters", str(ctx.exception))

    def test_bars_fit_all_ten_teams(self):
        s = sketch_story()
        s["scenes"][1]["board"]["items"] = [{"label": f"T{i}", "value": i} for i in range(10)]
        film.validate(s)
        s["scenes"][1]["board"]["items"].append({"label": "T10", "value": 10})
        with self.assertRaises(ValueError) as ctx:
            film.validate(s)
        self.assertIn("board bars needs 2-10 items", str(ctx.exception))

    def test_host_must_be_in_the_cast(self):
        s = sketch_story()
        s["host"] = "nobody"
        with self.assertRaises(ValueError) as ctx:
            film.validate(s)
        self.assertIn("host must be a cast member", str(ctx.exception))

    def test_items_follow_the_narration(self):
        s = sketch_story()
        s["scenes"][0]["beats"].append(copy.deepcopy(s["scenes"][0]["beats"][0]))
        s["scenes"][0]["beats"][0]["show"] = 1
        s["scenes"][0]["beats"][1]["show"] = 3
        spec, _, _ = film.build_timeline(s, voices(s))
        sc = spec["scenes"][0]
        at, b0, b1 = sc["board"]["at"], sc["beats"][0], sc["beats"][1]
        self.assertEqual(len(at), 3)
        self.assertEqual(at, sorted(at))
        self.assertTrue(b0["a"] <= at[0] < b0["b"])
        self.assertTrue(all(b1["a"] <= t < b1["b"] for t in at[1:]))
        self.assertEqual((spec["host"], spec["lang"]), ("guide", "hi"))

    def test_items_spread_evenly_without_show(self):
        s = sketch_story()
        spec, _, _ = film.build_timeline(s, voices(s))
        for sc in spec["scenes"]:
            at = sc["board"]["at"]
            self.assertEqual(len(at), len(sc["board"]["items"]))
            self.assertEqual(at, sorted(at))
            self.assertTrue(all(sc["a"] <= t < sc["b"] for t in at))
            self.assertGreater(at[-1] - at[0], 30)  # not all at once

    def test_show_must_count_up_within_the_board(self):
        s = sketch_story()
        s["scenes"][0]["beats"][0]["show"] = 3
        s["scenes"][0]["beats"][1]["show"] = 2
        with self.assertRaises(ValueError) as ctx:
            film.validate(s)
        self.assertIn("scene 1 beat 2: show must be 1-3 and never go down", str(ctx.exception))


class SketchVoiceAndMetadataTests(unittest.TestCase):
    def test_signature_changes_with_language(self):
        s = sketch_story()
        hindi = film._signature(s)
        s["lang"] = "en"
        self.assertNotEqual(hindi, film._signature(s))

    def test_edge_failure_uses_one_voice_for_the_whole_film(self):
        s = sketch_story()
        calls = {"edge": 0, "kokoro": 0}

        def edge(text, voice, work, tag):
            calls["edge"] += 1
            if calls["edge"] == 3:
                raise ConnectionError("edge offline")
            return np.zeros(2400, np.float32) + .1, 24000

        def kokoro(text, voice, speed, lang):
            calls["kokoro"] += 1
            self.assertEqual((voice, lang), ("hm_omega", "hi"))
            return np.zeros(2400, np.float32) + .1, 24000

        lines = 2 + sum(len(sc["beats"]) for sc in s["scenes"])
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(film, "hindi_engine", return_value="edge"),                 mock.patch.object(film, "_speak_edge", edge), mock.patch.object(film, "_speak_kokoro", kokoro):
            data = film.record_voices(s, Path(tmp))
        self.assertEqual(data["engine"], "kokoro")
        self.assertEqual(calls["kokoro"], lines)  # every line, not only the ones after the failure

    def test_hindi_ending_is_hindi(self):
        self.assertTrue(film._ending_line(sketch_story()).startswith("तो जवाब ये है।"))

    def test_story_tags_replace_tech_history_tags(self):
        s = sketch_story()
        s["tags"], s["hashtags"] = ["IPL 2027", "IPL auction"], "#IPL2027 #IPLAuction"
        spec, _, total = film.build_timeline(s, voices(s))
        meta = film.metadata(s, spec, total)
        self.assertTrue(meta["description"].endswith("#IPL2027 #IPLAuction"))
        self.assertIn("IPL 2027", meta["tags"])
        self.assertNotIn("tech history", meta["tags"])

    def test_hindi_upload_is_marked_hi(self):
        from src import upload
        seen, hist = {}, {"films": []}
        with mock.patch.object(upload, "credentials_present", return_value=True),                 mock.patch.object(upload, "upload_video", side_effect=lambda out, meta, cfg: seen.update(cfg=cfg) or "vid123"),                 mock.patch.object(upload, "set_thumbnail"), mock.patch.object(film, "load_history", return_value=hist),                 mock.patch.object(film, "save_history"):
            film.upload_film(sketch_story(), Path("x.mp4"), {"cover": "c.jpg"}, {"upload": {"language": "en"}})
        self.assertEqual(seen["cfg"]["upload"]["language"], "hi")
        self.assertTrue(seen["cfg"]["upload"]["contains_synthetic_media"])

    def test_upload_records_niche_and_topic_for_the_planner(self):
        from src import upload
        hist = {"films": []}
        s = dict(sketch_story(), niche="ipl", topic="IPL 2027 auction preview")
        with mock.patch.object(upload, "credentials_present", return_value=True),                 mock.patch.object(upload, "upload_video", return_value="vid9"), mock.patch.object(upload, "set_thumbnail"),                 mock.patch.object(film, "load_history", return_value=hist), mock.patch.object(film, "save_history"):
            film.upload_film(s, Path("x.mp4"), {"cover": "c.jpg"}, {"upload": {}})
        self.assertEqual((hist["films"][0]["niche"], hist["films"][0]["topic"]), ("ipl", "IPL 2027 auction preview"))

    def test_the_workflow_never_uploads(self):
        text = (Path(film.ROOT) / ".github/workflows/sketch.yml").read_text(encoding="utf-8")
        self.assertIn("workflow_dispatch", text)
        self.assertNotIn("schedule:", text)
        self.assertNotIn("--upload", text)
        self.assertIn("upload-artifact", text)


if __name__ == "__main__":
    unittest.main()
