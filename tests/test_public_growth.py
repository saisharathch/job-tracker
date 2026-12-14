import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts.prepare_public_metadata import prepare
from scripts.public_health import check_live
from scripts.public_deployment import DeploymentError
from scripts.check_public_build import validate_snapshot

URL = "https://job-tracker-public.pages.dev"
NOW = datetime(2026, 12, 13, 14, tzinfo=timezone.utc)


class PublicGrowthTests(unittest.TestCase):
    def test_indexing_is_explicit_for_homepage_and_companies(self):
        marker = '<head><meta name="robots" content="noindex,nofollow"/></head>'
        with TemporaryDirectory() as path:
            root = Path(path)
            for enabled in (False, True):
                (root / "index.html").write_text(marker)
                prepare(root, URL, enabled)
                self.assertEqual((root / "sitemap.xml").exists(), enabled)
                self.assertIn("index,follow" if enabled else "noindex,nofollow", (root / "index.html").read_text())
                if enabled:
                    self.assertIn(f"<loc>{URL}/</loc>", (root / "sitemap.xml").read_text())
                    self.assertIn("Disallow: /jobs.json", (root / "robots.txt").read_text())
                else:
                    self.assertIn("Disallow: /", (root / "robots.txt").read_text())
            with self.assertRaises(ValueError):
                prepare(root, "https://private-job-tracker.onrender.com", True)

    def test_monitor_modes_and_stale_rejection(self):
        headers = {"Content-Security-Policy": "frame-ancestors 'none'"}
        def fetcher(generated, indexing=False):
            files = {"/": b'Job Tracker index,follow' if indexing else b'Job Tracker noindex,nofollow',
                     "/jobs.json": json.dumps({"version": 2, "generated_at": generated, "jobs": []}).encode(),
                     "/robots.txt": b"Allow: /" if indexing else b"Disallow: /",
                     "/sitemap.xml": URL.encode(),
                     "/manifest.webmanifest": b'{"start_url":"/","scope":"/"}',
                     "/release.json": json.dumps({"version":1,"revision":"a"*40,
                                                  "mode":"listings" if generated is not None else "directory",
                                                  "indexing":indexing}).encode()}
            def fetch(url):
                return files[url.removeprefix(URL)], headers
            return fetch
        self.assertIn("Revision: " + "a"*40, check_live(URL, False, False, fetcher(None), NOW))
        check_live(URL, True, True, fetcher(NOW.isoformat(), True), NOW)
        for timestamp in (None, (NOW-timedelta(hours=9)).isoformat(), (NOW+timedelta(hours=1)).isoformat()):
            with self.assertRaises(DeploymentError):
                check_live(URL, True, False, fetcher(timestamp), NOW)

    def test_v2_boundary_rejects_uncontrolled_values(self):
        row={"id":"a"*32,"company":"Example","title":"Software Engineer","location":"Chicago",
             "posted_date":"2026-12-13","last_seen_at":NOW.isoformat(),"job_url":"https://example.test/jobs/1",
             "careers_url":"https://example.test/careers","remote":False,"employment_type":"",
             "salary":"","skills":["Java"],"sponsorship":"stated","level":"Senior"}
        data={"version":2,"generated_at":NOW.isoformat(),"jobs":[row]}
        validate_snapshot(data)
        for patch in ({"skills":["private text"]},{"sponsorship":"private"},{"level":"private"},{"notes":"private"}):
            with self.assertRaises(ValueError):
                validate_snapshot(dict(data,jobs=[dict(row,**patch)]))
