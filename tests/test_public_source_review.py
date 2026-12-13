"""Offline catalog/review/audit contract tests. No live requests or Sheets."""
from datetime import date, datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock
import unittest

from scripts.public_source_review import (
    load_directory, directory_host, source_candidates, audit_batches,
    selected_batch, audit_links, report,
)
from tracker.link_health import CAP, HOST_CAP, MAX_HTTP
from tracker.public_board import load_sources

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 13)


class PublicSourceReviewTests(unittest.TestCase):
    def test_every_public_directory_entry_matches_repository_career_link(self):
        entries = load_directory()
        self.assertEqual(len(entries), 50)
        self.assertTrue(any(e["name"] == "Walmart" and e["url"] == "https://careers.walmart.com/us/en/home" for e in entries))
        rows = source_candidates(entries, {}, TODAY)
        self.assertEqual(len(rows), len(entries))
        self.assertEqual(sum(row[3].startswith("Candidate") for row in rows), 41)
        self.assertEqual(next(row for row in rows if row[0] == "Walmart")[3], "Career link only")
        self.assertTrue(all(row[3] != "Review recorded/current" for row in rows))

    def test_committed_approval_configuration_is_valid_even_in_directory_mode(self):
        config=json.loads((ROOT / "website/public-board-sources.json").read_text())
        load_sources(config, allow_empty=True)

    def test_directory_drift_or_duplicate_is_rejected(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            directory = root / "directory.ts"
            careers = root / "careers.ts"
            careers.write_text('export const careerPages:Record<string,string> = {"example":"https://career.example.com/jobs"};')
            directory.write_text('export const employers = [{"name":"Example","url":"https://career.example.com/jobs","category":"Software"}];')
            self.assertEqual(len(load_directory(directory, careers)), 1)
            directory.write_text('export const employers = [{"name":"Example","url":"https://career.example.com/wrong","category":"Software"}];')
            with self.assertRaises(ValueError):
                load_directory(directory, careers)
            directory.write_text('export const employers = [{"name":"Example","url":"https://career.example.com/jobs","category":"Software"},{"name":"EXAMPLE","url":"https://career.example.com/jobs","category":"Software"}];')
            with self.assertRaises(ValueError):
                load_directory(directory, careers)
        for invalid in ("http://example.com/jobs", "https://user@example.com/jobs", "https://127.0.0.1/jobs",
                        "https://127.1/jobs", "https://example.com:444/jobs", "https://example.com/a/../b",
                        "https://example.com/a#secret", "https://foo.local/a"):
            with self.subTest(url=invalid),self.assertRaises(ValueError):
                directory_host(invalid)

    def test_batches_cover_all_entries_with_fixed_budgets(self):
        from collections import Counter
        entries = load_directory()
        batches = audit_batches(entries)
        flattened = [e for batch in batches for e in batch]
        self.assertCountEqual([e["name"] for e in flattened], [e["name"] for e in entries])
        for batch in batches:
            hosts = Counter(directory_host(e["url"]) for e in batch)
            self.assertLessEqual(len(batch), CAP)
            self.assertLessEqual(max(hosts.values()), HOST_CAP)
            self.assertLessEqual(len(batch) + len(hosts), MAX_HTTP)
        self.assertEqual(selected_batch(batches, 1, TODAY), 1)
        self.assertIn(selected_batch(batches, 0, TODAY), range(1, len(batches)+1))
        with self.assertRaises(ValueError):
            selected_batch(batches, len(batches)+1, TODAY)

    def test_review_summary_is_advisory_and_does_not_export_evidence_reference(self):
        entries = load_directory()
        verified = {"Instacart":{"source":"greenhouse","listing_prefix":"https://job-boards.greenhouse.io/instacart/jobs/",
                     "review":{"basis":"employer_permission","reference":"internal-approval-id",
                               "reviewed_on":"2026-12-01","review_by":"2026-12-12"}}}
        rows = source_candidates(entries, verified, TODAY)
        self.assertEqual(next(row for row in rows if row[0] == "Instacart")[3], "Review expired or not yet current")
        batches = audit_batches(entries)
        auditor = Mock()
        auditor.check.side_effect = ["Missing HTTP 404/410", "Redirect review", *([None] * (len(batches[0])-2))]
        outcomes = audit_links(batches[0], auditor)
        result = report(entries, rows, 1, batches, outcomes, datetime(2026,12,13,tzinfo=timezone.utc))
        self.assertIn("Missing HTTP 404/410", result)
        self.assertIn("Redirect review", result)
        self.assertIn("Deferred by host or request budget", result)
        self.assertIn("No source was enabled or published", result)
        self.assertNotIn("internal-approval-id", result)
        self.assertEqual(auditor.check.call_count,len(batches[0]))

    def test_source_review_workflow_is_read_only_main_only_and_opt_in_live_manual(self):
        content=(ROOT / ".github/workflows/public-source-review.yml").read_text()
        self.assertIn("contents: read",content)
        self.assertIn("github.ref == 'refs/heads/main'",content)
        self.assertIn("persist-credentials: false",content)
        self.assertIn("github.event_name == 'schedule' || inputs.live_links == true",content)
        self.assertIn("python -m scripts.public_source_review",content)
        for private in ("secrets.", "SHEET_ID", "GOOGLE_CREDENTIALS", "wrangler", "git push"):
            self.assertNotIn(private,content)


if __name__ == "__main__":
    unittest.main()
