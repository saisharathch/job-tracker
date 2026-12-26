"""Regression coverage for native source identity and safe action reports."""
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from tracker.board_integrity import BoardBatch, complete_board
from tracker.source_health import (classify, guard_batch, listing_identity, native_api,
                                   render_alerts, request_json, SourceDrift)

ROOT = Path(__file__).resolve().parents[1]
GH = "https://boards-api.greenhouse.io/v1/boards/sample/jobs"


def job(url):
    return SimpleNamespace(url=url, description="Full job description")


class SourceHealthTests(unittest.TestCase):
    def test_native_request_refuses_redirect_before_body(self):
        for endpoint in (GH, "https://api.ashbyhq.com/posting-api/job-board/sample",
                         "https://api.lever.co/v0/postings/sample"):
            session = Mock()
            session.get.return_value.status_code = 302
            session.get.return_value.headers = {"Location": "https://evil.example/?secret=private"}
            with self.assertRaises(SourceDrift) as cm:
                request_json(session, endpoint, {"content": "true"})
            session.get.assert_called_once_with(endpoint, params={"content": "true"}, timeout=30, allow_redirects=False)
            session.get.return_value.json.assert_not_called()
            self.assertNotIn("private", str(cm.exception))

    def test_successful_native_response_and_unrelated_requests(self):
        session = Mock()
        response = session.get.return_value
        response.status_code = 200
        response.json.return_value = {"jobs": []}
        self.assertEqual(request_json(session, GH, {}), {"jobs": []})
        response.raise_for_status.assert_called_once()
        other = "https://api.smartrecruiters.com/v1/companies/sample/postings"
        request_json(session, other, {"limit": 100})
        session.get.assert_called_with(other, params={"limit": 100}, timeout=30)
        self.assertIsNone(native_api("https://api.ashbyhq.com.evil/postings"))

    def test_explicit_listing_namespaces_and_custom_urls(self):
        for url, expected in [
            ("https://job-boards.greenhouse.io/sample/jobs/123", ("greenhouse", "sample")),
            ("https://boards.greenhouse.io/embed/job_app?for=Sample&token=123", ("greenhouse", "sample")),
            ("https://job-boards.eu.greenhouse.io/sample/jobs/123", ("greenhouse", "sample")),
            ("https://jobs.ashbyhq.com/SAMPLE/abc", ("ashby", "sample")),
            ("https://jobs.lever.co/sample/abc", ("lever", "sample")),
            ("https://example.com/job/sample", None),
            ("https://jobs.ashbyhq.com.evil/sample/abc", None),
            ("https://job-boards.greenhouse.io/sample", None),
        ]:
            self.assertEqual(listing_identity(url), expected)

    def test_mixed_board_keeps_valid_observations_but_not_complete(self):
        good = job("https://jobs.ashbyhq.com/sample/abc")
        other = job("https://jobs.ashbyhq.com/different/abc")
        migrated = job("https://jobs.lever.co/sample/abc")
        custom = job("https://employer.example/jobs/1")
        batch = guard_batch(BoardBatch([good, other, migrated, custom], {"malformed": 1}), "ashby", "sample")
        self.assertEqual(batch, [good, custom])
        self.assertEqual(batch.issues, {"malformed": 1, "source_identity_mismatch": 2})
        self.assertFalse(complete_board(batch))

    def test_all_conflicting_rows_fail_closed(self):
        with self.assertRaises(SourceDrift):
            guard_batch(BoardBatch([job("https://jobs.lever.co/other/abc")]), "lever", "sample")

    def test_same_board_and_unknown_custom_not_changed(self):
        batch = BoardBatch([job("https://jobs.lever.co/SAMPLE/abc"), job("https://employer.example/job")])
        self.assertIs(guard_batch(batch, "lever", "sample"), batch)
        self.assertTrue(complete_board(batch))
        self.assertIs(guard_batch(batch, "custom", "custom"), batch)

    def test_failure_classification_and_no_payload_in_summary(self):
        cases = [(404, "Board not found"), (410, "Board not found"), (403, "Access denied"),
                 (429, "Rate limited"), (503, "Provider unavailable"), (None, "Collection unconfirmed")]
        alerts = []
        for code, expected in cases:
            err = RuntimeError("secret-response-body")
            err.response = SimpleNamespace(status_code=code)
            signal, action = classify(err)
            self.assertEqual(signal, expected)
            alerts.append(("Cow|\n<script>", signal, action))
        signal, action = classify(SourceDrift("secret-location"))
        self.assertEqual(signal, "Source identity conflict")
        alerts.append(("Example", signal, action))
        rendered = render_alerts(alerts)
        self.assertNotIn("secret", rendered)
        self.assertNotIn("<script>", rendered)
        self.assertIn("Board not found", rendered)
        self.assertIn("No extra network requests", rendered)

    def test_integration_reports_before_checkpoint_and_guards_all_native_adapters(self):
        main = (ROOT / "tracker/main.py").read_text()
        adapters = (ROOT / "tracker/adapters.py").read_text()
        self.assertLess(main.index("render_alerts(alerts)"), main.index("finish_collection(errors, {j.company"))
        self.assertIn('return request_json(_session, url, params)', adapters)
        self.assertEqual(adapters.count("return guard_batch("), 3)
        self.assertIn("Source identity conflict", main)


if __name__ == "__main__":
    unittest.main()
