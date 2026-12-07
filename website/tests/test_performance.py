"""Phase 13 performance diagnostics and deterministic regression budgets."""
import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from website import benchmark, server


class PerformanceTests(unittest.TestCase):
    def test_synthetic_performance_budgets(self):
        result = benchmark.synthetic()
        self.assertLess(result["page_bytes"], result["full_bytes"])

    def test_request_timings_are_isolated_and_cache_aware(self):
        with patch.object(server, "_cache", {}), \
             patch.dict(os.environ, {"GOOGLE_CLIENT_ID": "test", "ALLOWED_EMAILS": "owner@example.com"}), \
             patch.object(server.id_token, "verify_oauth2_token", return_value={"email": "owner@example.com", "email_verified": True}), \
             patch.object(server, "mirror_company_rows", return_value=None), \
             patch.object(server.sheet, "connect"), \
             patch.object(server, "company_rows", return_value=benchmark.synthetic_rows()[:40]):
            client = TestClient(server.app)
            headers = {"Authorization": "Bearer test"}
            first = client.get("/api/jobs?limit=20&q=engineer", headers=headers)
            self.assertEqual(first.status_code, 200)
            self.assertEqual(first.headers["x-tracker-cache"], "miss")
            self.assertEqual(first.headers["cache-control"], "private, no-store")
            timing = first.headers["server-timing"]
            for name in ("app", "auth", "sheets", "filter", "page"):
                self.assertRegex(timing, rf"(?:^|, ){name};dur=\d+\.\d")
            cached = client.get("/api/jobs?limit=20&offset=20&q=engineer", headers=headers)
            self.assertEqual(cached.status_code, 200)
            self.assertEqual(cached.headers["x-tracker-cache"], "hit")
            self.assertIn("auth;dur=", cached.headers["server-timing"])
            self.assertIn("page;dur=", cached.headers["server-timing"])
            self.assertNotIn("sheets;", cached.headers["server-timing"])
            self.assertNotIn("filter;", cached.headers["server-timing"])
            denied = client.get("/api/jobs?limit=20")
            self.assertEqual(denied.status_code, 401)
            self.assertRegex(denied.headers["server-timing"], r"^app;dur=\d+\.\d$")
            health = client.get("/api/health")
            self.assertEqual(health.status_code, 200)
            self.assertRegex(health.headers["server-timing"], r"^app;dur=\d+\.\d$")


if __name__ == "__main__":
    unittest.main()
