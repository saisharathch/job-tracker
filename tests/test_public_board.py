"""Synthetic tests: no live Sheets, external network, or deployment."""
from datetime import datetime, timezone, timedelta
import unittest

from tracker.public_board import load_sources, export_row, snapshot, reviewed_links
from tracker.link_health import HEADERS as LINK_HEADERS

NOW = datetime(2026, 12, 10, 15, 0, tzinfo=timezone.utc)
APPROVAL = {"company": "Example", "source": "greenhouse",
            "listing_prefix": "https://careers.example.com/jobs/",
            "careers_url": "https://careers.example.com/",
            "review": "synthetic test only"}
ROW = {"company": "Example", "source": "greenhouse", "status": "Active",
       "missing_runs": "0", "last_seen": "2026-12-10 13:00",
       "posted_date": "2026-12-09", "job_url": "https://careers.example.com/jobs/123",
       "title": "Software Engineer", "location": "Chicago, IL", "remote": "Yes",
       "salary": "$100,000 - $120,000/year", "employment_type": "full-time",
       "notes": "private", "job_key": "private", "tracking_status": "Applied",
       "match_score": "99", "missing_resume_skills": "private", "match_reason": "private"}


class PublicBoardTests(unittest.TestCase):
    def test_exact_public_schema(self):
        job = export_row(ROW, APPROVAL, NOW)
        self.assertEqual(set(job), {"id", "company", "title", "location", "posted_date",
                                    "last_seen_at", "job_url", "careers_url", "remote",
                                    "employment_type", "salary"})
        self.assertNotIn("private", str(job))
        self.assertEqual(job["salary"], ROW["salary"])
        self.assertTrue(job["remote"])
        self.assertEqual(job, export_row(dict(ROW, notes="changed"), APPROVAL, NOW))

    def test_reject_unapproved_or_stale(self):
        for patch in ({"company": "Other"}, {"source": "other"}, {"status": "Closed"},
                      {"missing_runs": "1"}, {"last_seen": "2026-12-10 06:59"},
                      {"last_seen": "2026-12-10 15:01"}, {"posted_date": "2026-11-10"},
                      {"posted_date": "2026-12-11"}, {"posted_date": ""},
                      {"title": "Contact user@example.com"}, {"location": "<script>"}):
            with self.subTest(patch=patch):
                self.assertIsNone(export_row(dict(ROW, **patch), APPROVAL, NOW))

    def test_reject_unsafe_links(self):
        for url in ("https://careers.example.com.evil.test/jobs/123",
                    "https://careers.example.com/jobs/../private",
                    "https://careers.example.com/jobs/%2e%2e/private",
                    "https://careers.example.com/jobs/123?token=private",
                    "https://user@careers.example.com/jobs/123",
                    "http://careers.example.com/jobs/123",
                    "https://careers.example.com/jobs-other/123"):
            with self.subTest(url=url):
                self.assertIsNone(export_row(dict(ROW, job_url=url), APPROVAL, NOW))

    def test_optional_evidence(self):
        job = export_row(dict(ROW, salary="private notes", employment_type="unknown"), APPROVAL, NOW)
        self.assertEqual(job["salary"], "")
        self.assertEqual(job["employment_type"], "")

    def test_approval_fail_closed(self):
        for config in ({"sources": []}, {"sources": [dict(APPROVAL, review="")]},
                       {"sources": [APPROVAL, APPROVAL]},
                       {"sources": [dict(APPROVAL, listing_prefix="https://careers.example.com/")]}):
            with self.assertRaises(ValueError):
                load_sources(config)

    def test_batch_completeness_and_deduplication(self):
        sources = load_sources({"sources": [APPROVAL]})
        rows = [list(ROW), list(ROW.values()), list(ROW.values())]
        self.assertEqual(len(snapshot(sources, [("Example", rows)], NOW)["jobs"]), 1)
        with self.assertRaises(ValueError):
            snapshot(sources, [], NOW)
        with self.assertRaises(ValueError):
            snapshot(sources, [("Other", rows)], NOW)
        with self.assertRaises(ValueError):
            snapshot(sources, [("Example", [["notes"], ["private"]])], NOW)

    def test_recent_exact_link_hold_and_expiry(self):
        url = ROW["job_url"]
        report = [LINK_HEADERS, ["private", "Example", url, NOW.isoformat(),
                                 "Review repeated missing", "2", (NOW+timedelta(days=1)).isoformat()]]
        held = reviewed_links(report, NOW)
        sources = load_sources({"sources": [APPROVAL]})
        rows = [list(ROW), list(ROW.values())]
        self.assertEqual(snapshot(sources, [("Example", rows)], NOW, held)["jobs"], [])
        self.assertEqual(reviewed_links(report, NOW+timedelta(days=3)), set())
        self.assertEqual(len(snapshot(sources, [("Example", rows)], NOW, {("private", url+"/other")})["jobs"]), 1)

    def test_dedup_keeps_earliest_posting_and_freshest_observation(self):
        later = dict(ROW, posted_date="2026-12-10", last_seen="2026-12-10 14:00")
        sources = load_sources({"sources": [APPROVAL]})
        def produce(rows):
            return snapshot(sources, [("Example", [list(ROW), *[list(r.values()) for r in rows]])], NOW)
        first = produce([ROW, later])
        self.assertEqual(first, produce([later, ROW]))
        self.assertEqual(first["jobs"][0]["posted_date"], ROW["posted_date"])
        self.assertEqual(first["jobs"][0]["last_seen_at"], "2026-12-10T14:00:00+00:00")

    def test_native_tracking_removal_requires_board_and_requisition_identity(self):
        approval = dict(APPROVAL, listing_prefix="https://job-boards.greenhouse.io/acme/jobs/")
        row = dict(ROW, job_key="greenhouse:acme:123", job_url=approval["listing_prefix"]+"123?gh_src=test")
        self.assertEqual(export_row(row, approval, NOW)["job_url"], approval["listing_prefix"]+"123")
        self.assertIsNone(export_row(dict(row, job_key="greenhouse:acme:456"), approval, NOW))
