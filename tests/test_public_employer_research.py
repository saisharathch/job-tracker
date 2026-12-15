"""Research evidence must not mutate or impersonate the actual review gates."""
import copy
from datetime import date
import json
from pathlib import Path
import unittest
from unittest.mock import Mock

from scripts.public_employer_pilot import CONFIG, Probe, load_pilot, report as pilot_report
from scripts.public_employer_research import RESEARCH, public_ref, report, validate_research
from scripts.public_source_onboarding import candidate_inventory
from scripts.public_source_review import APPROVALS

TODAY = date(2026, 12, 15)


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(RESEARCH.read_text())
        self.pilot, self.records = load_pilot(json.loads(CONFIG.read_text()), candidate_inventory())

    def test_covers_all_candidates_and_provider_references(self):
        day, rows = validate_research(self.data, self.pilot)
        self.assertEqual(day, TODAY)
        self.assertEqual(set(rows), {c["company"] for c in self.pilot})
        self.assertEqual(rows["Airtable"]["identity_observation"], "alternate_provider_observed")
        self.assertEqual(rows["Abridge"]["identity_observation"], "board_case_difference")
        self.assertEqual(rows["Cloudflare"]["identity_observation"], "board_redirect_observed")

    def test_no_implicit_attestation_or_network(self):
        before = CONFIG.read_bytes(), APPROVALS.read_bytes()
        get = Mock(side_effect=AssertionError("Unexpected HTTP"))
        for batch in (1, 2):
            output = report(self.data, self.pilot, {}, {}, TODAY, batch)
            self.assertIn("Observations are not grants", output)
            self.assertIn("Permission review required", output)
            result = pilot_report(self.pilot, {}, {}, TODAY, batch, True, Probe(get, lambda _: None))
            self.assertEqual(result["http_requests"], 0)
            self.assertEqual(result["publish_ready_verified"], 0)
        get.assert_not_called()
        self.assertEqual(before, (CONFIG.read_bytes(), APPROVALS.read_bytes()))

    def test_rejects_missing_duplicate_or_drifted_identity(self):
        for mutate in (
            lambda d: d["employers"].pop(),
            lambda d: d["employers"].append(d["employers"][0]),
            lambda d: d["employers"][0].update(source="greenhouse"),
            lambda d: d["employers"][0].update(careers_url="https://example.org"),
            lambda d: d["employers"][0].update(collection_review={"scope": "approved"}),
            lambda d: d["employers"][0].update(identity_observation="approved"),
            lambda d: d["employers"][0].update(identity_observation="exact_board_observed"),
            lambda d: d["employers"][0].update(observed_board=None),
        ):
            data = copy.deepcopy(self.data)
            mutate(data)
            with self.assertRaises(ValueError):
                validate_research(data, self.pilot)

    def test_safe_public_refs(self):
        for ref in ("https://user:pass@example.org/", "http://example.org/",
                    "https://example.org/?secret=123", "https://example.org/#token",
                    "https://www.carvana.com/careers/apply?gh_jid=123&token=abc"):
            self.assertFalse(public_ref(ref))
        self.assertTrue(public_ref("https://www.carvana.com/careers/apply?gh_jid=123"))
        self.assertTrue(public_ref("https://www.abridge.com/terms"))

    def test_old_and_future_research_are_flagged(self):
        for day, status in ((date(2027, 4, 1), "refresh_due"), (date(2026, 12, 14), "future")):
            output = report(self.data, self.pilot, {}, {}, day, 1)
            self.assertIn(status, output)
            self.assertIn("Refresh research", output)

    def test_workflow_runs_offline_report_and_retains_existing_limits(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/public-employer-pilot.yml").read_text()
        self.assertIn('python -m scripts.public_employer_research --batch "$BATCH"', workflow)
        self.assertIn("contents: read", workflow)
        self.assertIn("default: false", workflow)
        self.assertIn("refs/heads/main", workflow)
        self.assertNotIn("secrets.", workflow)
        self.assertNotIn("contents: write", workflow)


if __name__ == "__main__":
    unittest.main()
