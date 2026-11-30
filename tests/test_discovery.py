import datetime as dt
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src import discovery, upload
from src.common import load_config


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.now = dt.datetime(2026, 11, 30, tzinfo=dt.timezone.utc)
        self.cfg = {"discovery": {"enabled": True, "region": "IN"}}
        self.script = {"topic": "USB", "sentences": [{"text": "USB C replaced the older USB connector"}]}

    def test_only_fresh_grounded_related_trends_are_selected(self):
        stamp = self.now.isoformat()
        terms = ["USB C", "Cricket", "USB fire hazard", "Viral"]
        snapshot = {"fetched_at": stamp, "region": "IN", "trends": [
            {"term": term, "observed_at": stamp, "source_url": "https://trends.google.com/trending/rss?geo=IN"}
            for term in terms]}
        plan = discovery.package(self.script, self.cfg, snapshot, self.now)
        self.assertEqual(plan["trend_hashtags"], ["#USBC"])
        snapshot["fetched_at"] = (self.now - dt.timedelta(days=3)).isoformat()
        self.assertFalse(discovery.package(self.script, self.cfg, snapshot, self.now)["matched_trends"])
        snapshot["fetched_at"], snapshot["region"] = stamp, "US"
        self.assertFalse(discovery.package(self.script, self.cfg, snapshot, self.now)["matched_trends"])

    def test_mentions_require_explicit_verified_topic_match(self):
        self.cfg["discovery"]["verified_mentions"] = [
            {"handle": "@Correct", "topics": ["USB"], "source_url": "https://example.com/official"},
            {"handle": "@Unrelated", "topics": ["Moon"], "source_url": "https://example.com/official"},
            {"handle": "@NoEvidence", "topics": ["USB"]}]
        self.assertEqual(discovery.package(self.script, self.cfg, {}, self.now)["mentions"], ["@Correct"])

    def test_refresh_reads_dated_feed_and_network_failure_preserves_cache(self):
        xml = b'<rss><channel><item><title>USB C</title><pubDate>Mon, 30 Nov 2026 00:00:00 GMT</pubDate></item></channel></rss>'
        fake = SimpleNamespace(content=xml, raise_for_status=lambda: None)
        with tempfile.TemporaryDirectory() as folder, patch.object(discovery, "CACHE", Path(folder) / "trends.json"), \
                patch.object(discovery.requests, "get", return_value=fake) as get:
            discovery.refresh(self.cfg, self.now)
            self.assertTrue(discovery.CACHE.exists())
            saved = discovery.CACHE.read_bytes()
            get.side_effect = discovery.requests.Timeout()
            discovery.refresh(self.cfg, self.now)
            self.assertEqual(discovery.CACHE.read_bytes(), saved)

    def test_metadata_includes_topic_hashtag_and_comment_handoff(self):
        script = dict(self.script, title="Your USB cable hides a design", tags=["USB", "computer cable"], description="USB design")
        with patch.object(discovery, "CACHE", Path("does-not-exist.json")):
            meta = upload.build_metadata(script, load_config(), [])
        self.assertIn("#USB", meta["description"])
        self.assertIn("first_comment", meta["engagement_plan"])
        self.assertIn("platform", meta["engagement_plan"]["audio"]["trending_sound"])
        with tempfile.TemporaryDirectory() as folder:
            pack = discovery.write_pack(Path(folder) / "sample.mp4", meta)
            self.assertIn(meta["pinned_comment"], pack.read_text(encoding="utf-8"))
            self.assertIn("No fresh, relevant trend matched", pack.read_text(encoding="utf-8"))
