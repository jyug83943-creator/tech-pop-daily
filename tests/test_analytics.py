"""YouTube Analytics snapshot filling, with a fake API client (no network)."""
import datetime as dt
import unittest

from src import analytics


class FakeHttpError(Exception):
    def __init__(self, status):
        super().__init__(f"HTTP {status}")
        self.resp = type("R", (), {"status": status})()


class FakeApi:
    def __init__(self, refuse_engaged=False):
        self.calls, self.refuse = [], refuse_engaged

    def reports(self):
        return self

    def query(self, **kw):
        self.calls.append(kw)
        names = kw["metrics"].split(",")
        if self.refuse and "engagedViews" in names:
            raise FakeHttpError(400)
        values = {"engagedViews": 1200, "averageViewPercentage": 87.5, "averageViewDuration": 21,
                  "subscribersGained": 4, "likes": 50, "comments": 3, "shares": 2}
        resp = {"columnHeaders": [{"name": n} for n in names], "rows": [[values[n] for n in names]]}
        return type("Q", (), {"execute": lambda self: resp})()


HISTORY = {"videos": [{"video_id": "abc", "date": "2026-11-01 13:30"}]}


class AnalyticsTest(unittest.TestCase):
    def test_window_counts_whole_days(self):
        self.assertEqual(analytics.window("2026-11-01 13:30", 48), (dt.date(2026, 11, 1), dt.date(2026, 11, 2)))
        self.assertEqual(analytics.window("2026-11-01 13:30", 168)[1], dt.date(2026, 11, 7))

    def test_fills_due_rows_only(self):
        rows = [{"video_id": "abc", "snapshot_hours": "48"}, {"video_id": "abc", "snapshot_hours": "168"}]
        api = FakeApi()
        n = analytics.fill_rows(rows, HISTORY, api, today=dt.date(2026, 11, 5))
        self.assertEqual(n, 1)
        self.assertEqual(rows[0]["engaged_views"], "1200")
        self.assertEqual(rows[0]["average_percentage_viewed"], "87.5")
        self.assertIn("2026-11-01..2026-11-02", rows[0]["measured_by"])
        self.assertNotIn("engaged_views", rows[1], "168h window not final yet")
        self.assertEqual(api.calls[0]["filters"], "video==abc")

    def test_keeps_hand_typed_studio_values(self):
        rows = [{"video_id": "abc", "snapshot_hours": "48", "engaged_views": "999"}]
        api = FakeApi()
        self.assertEqual(analytics.fill_rows(rows, HISTORY, api, today=dt.date(2026, 12, 1)), 0)
        self.assertEqual(rows[0]["engaged_views"], "999")
        self.assertEqual(api.calls, [])

    def test_refused_engaged_views_stays_blank_never_raw_views(self):
        rows = [{"video_id": "abc", "snapshot_hours": "48"}]
        analytics.fill_rows(rows, HISTORY, FakeApi(refuse_engaged=True), today=dt.date(2026, 12, 1))
        self.assertNotIn("engaged_views", rows[0])
        self.assertEqual(rows[0]["subscribers_gained"], "4")

    def test_api_failure_never_raises(self):
        class Broken(FakeApi):
            def query(self, **kw):
                raise FakeHttpError(403)
        rows = [{"video_id": "abc", "snapshot_hours": "48"}]
        self.assertEqual(analytics.fill_rows(rows, HISTORY, Broken(), today=dt.date(2026, 12, 1)), 0)


if __name__ == "__main__":
    unittest.main()
