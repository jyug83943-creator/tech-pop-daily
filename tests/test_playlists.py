import unittest

from src import playlists


class PlaylistTests(unittest.TestCase):
    def test_series_title_strips_part(self):
        v = {"topic": "Pointing stick — Part 2", "episode": {"series_id": "x"}}
        self.assertEqual(playlists.playlist_title(v), "Pointing stick: the full story" + playlists.SUFFIX)

    def test_playlist_title_for_serial(self):
        v = {"topic": "The Vanished Log — Part 2", "episode": {"series_id": "the-vanished-log", "part": 2}, "kind": "serial"}
        self.assertEqual(playlists.playlist_title(v), "The Vanished Log: the full story" + playlists.SUFFIX)

    def test_category_title_and_fallback(self):
        self.assertTrue(playlists.playlist_title({"category": "tech history"}).startswith("Tech history"))
        self.assertTrue(playlists.playlist_title({}).startswith("Hidden tech history"))

    def test_plan_skips_added_old_and_unuploaded(self):
        vids = [{"video_id": "a", "date": "2026-11-10 10:00"}, {"video_id": "b", "date": "2026-11-10"},
                {"video_id": None, "date": "2026-11-10"}, {"video_id": "c", "date": "2026-10-01"}]
        todo = playlists.plan(vids, {"added": {"b": "p"}})
        self.assertEqual([t[0] for t in todo], ["a"])


if __name__ == "__main__":
    unittest.main()
