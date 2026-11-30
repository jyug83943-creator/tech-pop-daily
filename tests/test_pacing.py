import datetime as dt
import unittest

from src import pacing

NOW = dt.datetime(2026, 11, 30, 9, 0, tzinfo=dt.timezone.utc)
CFG = {"upload": {"max_public_per_day": 3, "defer_time_utc": "11:07"}}


def shorts(day, n):
    return [{"date": f"{day} 0{i}:00", "video_id": f"v{day}{i}"} for i in range(n)]


class PublicDays(unittest.TestCase):
    def test_counts_every_kind_on_release_day(self):
        h = {"videos": shorts("2026-11-30", 2) + [{"date": "2026-11-30 10:00", "video_id": None}],
             "serials": [{"date": "2026-11-30", "video_id": "s1"}],
             "films": [{"date": "2026-11-29", "publish_at": "2026-11-30T05:07:00Z", "film_id": "f1",
                        "teasers": [{"id": "t1", "publish_at": "2026-12-01T13:00:00Z"}, {"pending": True}]}],
             "cinema": [{"date": "2026-11-28", "film_id": "c1",
                         "shorts": [{"part": 1, "id": "p1", "publish_at": None},
                                    {"part": 2, "id": "p2", "publish_at": "2026-11-29T14:37:00Z"}]}]}
        c = pacing.public_days(h)
        self.assertEqual(c["2026-11-30"], 4)  # 2 Shorts + serial + film; ID-less entry not counted
        self.assertEqual(c["2026-12-01"], 1)  # teaser; pending teaser not counted
        self.assertEqual(c["2026-11-28"], 2)  # cinema film + part 1 inherits record date
        self.assertEqual(c["2026-11-29"], 1)


class Defer(unittest.TestCase):
    def test_private_or_unlisted_upload_is_never_given_a_public_release(self):
        full = {"videos": shorts("2026-11-30", 3)}
        for privacy in ("private", "unlisted"):
            cfg = {"upload": {**CFG["upload"], "privacy": privacy}}
            self.assertIsNone(pacing.defer({}, cfg, full, NOW))
        self.assertIsNotNone(pacing.defer({}, {"upload": {**CFG["upload"], "privacy": "public"}}, full, NOW))

    def test_room_left_publishes_now(self):
        self.assertIsNone(pacing.defer({}, CFG, {"videos": shorts("2026-11-30", 2)}, NOW))

    def test_full_day_moves_to_next_free_day(self):
        h = {"videos": shorts("2026-11-30", 3) + shorts("2026-12-01", 3)}
        self.assertEqual(pacing.defer({}, CFG, h, NOW), "2026-12-02T11:07:00Z")

    def test_scheduled_upload_keeps_time_of_day(self):
        h = {"videos": shorts("2026-12-03", 3)}
        meta = {"publish_at": "2026-12-03T14:37:00Z"}
        self.assertEqual(pacing.defer(meta, CFG, h, NOW), "2026-12-04T14:37:00Z")
        self.assertIsNone(pacing.defer({"publish_at": "2026-12-05T14:37:00Z"}, CFG, h, NOW))

    def test_off_without_cap(self):
        h = {"videos": shorts("2026-11-30", 9)}
        self.assertIsNone(pacing.defer({}, {"upload": {}}, h, NOW))


if __name__ == "__main__":
    unittest.main()
