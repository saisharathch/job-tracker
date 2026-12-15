from datetime import date
import json
from pathlib import Path
import unittest
from unittest.mock import Mock

from scripts.public_employer_pilot import (
    CONFIG, HTTP_CAP, SAMPLE_CAP, SCOPE, BODY_CAP, Probe, inspect_payload,
    load_pilot, markdown, report,
)
from scripts.public_source_onboarding import candidate_inventory, identity
from tracker.public_board import CONFIG as APPROVALS

TODAY = date(2026, 12, 15)


class PilotTests(unittest.TestCase):
    def setUp(self):
        self.config = dict(json.loads(CONFIG.read_text()), evidence=[])
        self.candidates = candidate_inventory()
        self.pilot, _ = load_pilot(self.config, self.candidates)
        self.affirm = self.pilot[1]

    def record(self, candidate=None):
        return dict(identity(candidate or self.affirm),
                    identity_review={"reference": "https://example.org/careers",
                                     "reviewed_on": "2026-12-01", "review_by": "2027-01-01"},
                    collection_review={"scope": SCOPE, "basis": "employer_permission",
                                       "reference": "TEST-ONLY-123",
                                       "reviewed_on": "2026-12-01", "review_by": "2027-01-01"})

    def configure(self, records):
        cfg = dict(self.config, evidence=records)
        return load_pilot(cfg, self.candidates)

    def test_empty_evidence_even_live_never_requests(self):
        self.assertEqual(len(self.pilot), 10)
        self.assertEqual(self.config["evidence"], [])
        original_approvals = APPROVALS.read_bytes()
        get = Mock(side_effect=AssertionError("network must not run"))
        for batch in (1, 2):
            result = report(self.pilot, {}, {}, TODAY, batch, True, Probe(get, lambda _: None))
            self.assertEqual(result["http_requests"], 0)
            self.assertEqual(result["publish_ready_verified"], 0)
            self.assertEqual(sum(r["dry_run"] == "withheld_evidence" for r in result["employers"]), 5)
        get.assert_not_called()
        self.assertEqual(APPROVALS.read_bytes(), original_approvals)

    def test_partial_expired_future_and_offline(self):
        for field, value in (("identity_review", None), ("collection_review", None),
                             ("collection_review", dict(self.record()["collection_review"], review_by="2026-12-02")),
                             ("identity_review", dict(self.record()["identity_review"], reviewed_on="2026-12-16"))):
            record = dict(self.record(), **{field: value})
            pilot, records = self.configure([record])
            get = Mock(side_effect=AssertionError("network must not run"))
            result = report(pilot, records, {}, TODAY, 1, True, Probe(get, lambda _: None))
            self.assertFalse(result["employers"][1]["collection_eligible"])
            get.assert_not_called()
        pilot, records = self.configure([self.record()])
        get = Mock()
        result = report(pilot, records, {}, TODAY, 1, False, Probe(get, lambda _: None))
        self.assertEqual(result["employers"][1]["dry_run"], "offline")
        get.assert_not_called()

    def test_rejects_mismatch_duplicate_and_bad_scope(self):
        invalid = [dict(self.record(), careers_url="https://example.org"),
                   dict(self.record(), identity_review=dict(self.record()["identity_review"],
                        reference=self.affirm["careers_url"])),
                   dict(self.record(), collection_review=dict(self.record()["collection_review"], scope="publish")),
                   dict(self.record(), collection_review=dict(self.record()["collection_review"], reference="secret?token=1"))]
        for rec in invalid:
            with self.subTest(rec=rec), self.assertRaises(ValueError):
                self.configure([rec])
        with self.assertRaises(ValueError):
            self.configure([self.record(), self.record()])
        with self.assertRaises(ValueError):
            load_pilot(dict(self.config, pilot_companies=["Affirm"] * 5), self.candidates)

    def test_live_sample_aggregate_only(self):
        row = {"id": 1, "title": "PRIVATE-SAMPLE-TITLE", "location": {"name": "Somewhere"},
               "absolute_url": self.affirm["listing_prefix"] + "1", "first_published": "2026-12-10"}
        payload = {"jobs": [row, row, dict(row, id=2, updated_at="2026-12-15", first_published=None), None]}
        get = Mock(side_effect=[(200, b"User-agent: *\nAllow: /"), (200, json.dumps(payload).encode())])
        pilot, records = self.configure([self.record()])
        result = report(pilot, records, {}, TODAY, 1, True, Probe(get, lambda _: None))
        calls = get.call_args_list
        self.assertEqual([c.args[0] for c in calls], [
            "https://boards-api.greenhouse.io/robots.txt",
            "https://boards-api.greenhouse.io/v1/boards/affirm/jobs"])
        self.assertTrue(all(not c.kwargs["allow_redirects"] and c.kwargs["stream"] for c in calls))
        metrics = result["employers"][1]["sample"]["counts"]
        self.assertEqual(metrics["sample_shape_and_date_pass"], 1)
        self.assertEqual(metrics["duplicate_id"], 1)
        self.assertEqual(metrics["original_date_unestablished"], 1)
        self.assertEqual(metrics["invalid_native_link"], 1)
        self.assertEqual(metrics["malformed"], 1)
        self.assertEqual(result["publish_ready_verified"], 0)
        self.assertNotIn("PRIVATE-SAMPLE-TITLE", json.dumps(result) + markdown(result))
        self.assertNotIn("TEST-ONLY-123", json.dumps(result) + markdown(result))

    def test_conflict_with_production_prevents_probe(self):
        record = self.record()
        pilot, records = self.configure([record])
        approval = dict(identity(self.affirm), company="Another employer",
                        review={k: v for k, v in record["collection_review"].items() if k != "scope"})
        get = Mock()
        result = report(pilot, records, {"Another employer": approval}, TODAY, 1, True, Probe(get, lambda _: None))
        self.assertEqual(result["employers"][1]["dry_run"], "withheld_evidence")
        get.assert_not_called()

    def test_robots_and_rate_limits_fail_closed(self):
        for responses, expected in (
            ([(403, b"")], "robots_unavailable"),
            ([(200, b"User-agent: *\nDisallow: /")], "robots_disallowed"),
            ([(200, b"User-agent: *\nCrawl-delay: 10")], "robots_rate_limited"),
            ([(404, b""), (429, b"")], "access_deferred"),
            ([(404, b""), (302, b"")], "non_success_http"),
            ([(404, b""), (200, b"x" * (BODY_CAP + 1))], "response_or_connection_failure"),
            ([(404, b""), (200, b"not JSON")], "response_or_connection_failure"),
        ):
            get = Mock(side_effect=responses)
            probe = Probe(get, lambda _: None)
            self.assertEqual(probe.collect(self.affirm, TODAY), (expected, None))
            self.assertEqual(get.call_count, len(responses))
            if expected in ("access_deferred", "response_or_connection_failure", "robots_unavailable"):
                self.assertEqual(probe.collect(self.affirm, TODAY), ("host_deferred", None))
                self.assertEqual(get.call_count, len(responses))

    def test_batch_and_sample_caps_and_ashby_date(self):
        pilot, records = self.configure([self.record(c) for c in self.pilot])
        get = Mock(side_effect=lambda url, **kw: (404, b"") if url.endswith("robots.txt") else (200, b'{"jobs":[]}'))
        result = report(pilot, records, {}, TODAY, 1, True, Probe(get, lambda _: None))
        self.assertEqual(result["http_requests"], HTTP_CAP)
        self.assertEqual(sum(r["dry_run"] == "sample_inspected" for r in result["employers"]), 5)
        ashby = self.pilot[0]
        data = {"jobs": [{"id": str(i), "jobUrl": ashby["listing_prefix"] + str(i),
                          "title": "Job", "location": "US", "publishedAt": "2026-12-14"}
                         for i in range(SAMPLE_CAP + 1)]}
        sample = inspect_payload(data, ashby, TODAY)
        self.assertTrue(sample["sample_truncated"])
        self.assertEqual(sample["counts"]["sampled"], SAMPLE_CAP)
        self.assertEqual(sample["counts"]["original_date_unestablished"], SAMPLE_CAP)
        self.assertNotIn("sample_shape_and_date_pass", sample["counts"])
        with self.assertRaises(ValueError):
            report(pilot, records, {}, TODAY, 3, True, Probe(get, lambda _: None))

    def test_workflow_is_manual_unscheduled_and_read_only(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/public-employer-pilot.yml").read_text()
        for required in ("workflow_dispatch:", "default: false", "contents: read",
                         "persist-credentials: false", "refs/heads/main", "timeout-minutes: 5"):
            self.assertIn(required, workflow)
        for forbidden in ("schedule:", "secrets.", "contents: write", "git push", "deploy"):
            self.assertNotIn(forbidden, workflow)


if __name__ == "__main__":
    unittest.main()
