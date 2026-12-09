from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from database.migrate import write_sync_summary
from website import server
from website.sync_health import mirror_status, RecentTraffic


class SnapshotStatusTests(unittest.TestCase):
    def test_thresholds_and_invalidated_generation(self):
        now = datetime(2026, 12, 8, tzinfo=timezone.utc)
        for hours, expected in [(0, "current"), (4, "aging"), (8, "stale")]:
            with self.subTest(hours=hours):
                row = (now - timedelta(hours=hours), 5, 20, 3, 5)
                status = mirror_status(row, configured=True, now=now)
                self.assertEqual(status["mirror_status"], expected)
                self.assertEqual(status["snapshot_age_seconds"], hours * 3600)
                self.assertTrue(status["generation_complete"])
        row = (now, 5, 20, 3, 4)
        self.assertEqual(mirror_status(row, configured=True, now=now)["mirror_status"], "invalidated")
        self.assertEqual(mirror_status((now, 5, 20, 3, 5), configured=True, paused=True, now=now)["mirror_status"], "invalidated")

    def test_missing_config_and_missing_generation(self):
        self.assertEqual(mirror_status(None, configured=False)["mirror_status"], "not_configured")
        self.assertEqual(mirror_status(None, configured=True)["mirror_status"], "no_snapshot")


class TrafficTests(unittest.TestCase):
    def test_aggregate_only_data_routes_and_expire(self):
        now = [0]
        traffic = RecentTraffic(clock=lambda: now[0])
        traffic.record("/api/jobs", 200, 20)
        traffic.record("/api/jobs", 503, 1200)
        traffic.record("/api/views/{view}", 200, 1000)
        traffic.record("/api/views/{view}", 401, 1500)
        traffic.record("/api/jobs?search=private", 200, 5)
        traffic.record("/api/health", 200, 1)
        summary = traffic.snapshot()
        self.assertEqual((summary["requests"], summary["server_errors"], summary["slow_requests"]), (3, 1, 2))
        now[0] = 15 * 60
        self.assertEqual(traffic.snapshot()["requests"], 0)

    def test_storage_bounded(self):
        now = [0]
        traffic = RecentTraffic(clock=lambda: now[0])
        for minute in range(100):
            now[0] = minute * 60
            traffic.record("/api/jobs", 200, 1)
        self.assertEqual(len(traffic.buckets), 15)
        self.assertEqual(traffic.snapshot()["requests"], 15)


class PrivateStatusTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(server.app)
        env = patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "test", "ALLOWED_EMAILS": "owner@example.com", "DATABASE_URL": "configured"})
        env.start()
        self.addCleanup(env.stop)
        claims = patch.object(server.id_token, "verify_oauth2_token", return_value={"email": "owner@example.com", "email_verified": True})
        claims.start()
        self.addCleanup(claims.stop)
        self.headers = {"Authorization": "Bearer test"}

    def test_health_is_lightweight_and_status_requires_auth(self):
        with patch.object(server, "db_read") as db:
            self.assertEqual(self.client.get("/api/health").json(), {"status": "ok"})
            self.assertEqual(self.client.get("/api/sync-status").status_code, 401)
            db.assert_not_called()

    def test_status_uses_one_query_and_is_private(self):
        row = (datetime.now(timezone.utc), 5, 20, 3, 5)
        with patch.object(server, "db_read", return_value=row) as db, patch.object(server, "_mirror_disabled_until", 0):
            response = self.client.get("/api/sync-status", headers=self.headers)
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.headers["cache-control"], "private, no-store")
            self.assertEqual(response.json()["mirror_status"], "current")
            self.assertTrue(response.json()["generation_complete"])
            self.assertEqual(response.json()["job_count"], 20)
            self.assertIn("recent_api", response.json())
            db.assert_called_once()

    def test_unavailable_does_not_leak_error_details(self):
        with patch.object(server, "db_read", side_effect=RuntimeError("private password")):
            response = self.client.get("/api/sync-status", headers=self.headers)
            self.assertEqual(response.json()["mirror_status"], "unavailable")
            self.assertNotIn("password", response.text)

    def test_unconfigured_skips_query(self):
        with patch.dict(os.environ, {"DATABASE_URL": ""}), patch.object(server, "db_read") as db:
            response = self.client.get("/api/sync-status", headers=self.headers)
            self.assertEqual(response.json()["mirror_status"], "not_configured")
            db.assert_not_called()


class WorkflowSummaryTests(unittest.TestCase):
    def test_summary_counts_and_storage_labels(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "summary.md"
            with patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(path)}):
                write_sync_summary(sheets=10, jobs=20, applications=3, payload_bytes=1024**2,
                                   database_bytes=2*1024**2, changed=4, reused=6, elapsed=3.5)
            report = path.read_text()
            self.assertIn("4 / 6", report)
            self.assertIn("1.0 / 200 MiB guard", report)
            self.assertIn("2.0 / 300 MiB guard", report)
            self.assertIn("committed", report)
