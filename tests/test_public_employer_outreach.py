"""Offline outreach preparation; no messages or permissions are created."""
from datetime import date
import json
from pathlib import Path
import unittest

from scripts.public_employer_outreach import markdown, priority_packet, ORDER, LIMIT
from scripts.public_employer_pilot import CONFIG, load_pilot
from scripts.public_employer_research import RESEARCH, DISCREPANCIES
from scripts.public_source_onboarding import candidate_inventory

TODAY = date(2026, 12, 25)


class OutreachTests(unittest.TestCase):
    def setUp(self):
        config = json.loads(CONFIG.read_text())
        config['evidence'] = []  # synthetic no-permission state, even after future real approvals
        self.pilot, self.records = load_pilot(config, candidate_inventory())
        self.approvals = {}
        self.research = json.loads(RESEARCH.read_text())

    def test_prioritizes_five_without_claiming_permission(self):
        before = json.dumps(self.research, sort_keys=True)
        queue, selected = priority_packet(self.research, self.pilot, self.records, self.approvals, TODAY)
        self.assertEqual(len(queue), len(self.pilot))
        expected = sorted((r for r in queue if r["observation"]["identity_observation"] not in DISCREPANCIES),
                          key=lambda r: (ORDER.get(r["observation"]["identity_observation"], 99), r["candidate"]["company"].casefold()))[:LIMIT]
        self.assertEqual(selected, expected)
        self.assertEqual(json.dumps(self.research, sort_keys=True), before)
        self.assertFalse(self.approvals)
        self.assertFalse(self.records)

    def test_conflicting_boards_not_selected(self):
        queue, chosen = priority_packet(self.research, self.pilot, self.records, self.approvals, TODAY)
        by_name = {r["candidate"]["company"]: r for r in queue}
        for name, row in by_name.items():
            if row["observation"]["identity_observation"] in DISCREPANCIES:
                self.assertEqual(row["action"], "Resolve exact source identity first")
                self.assertNotIn(row, chosen)

    def test_stale_or_future_research_requires_refresh(self):
        for day in (date(2026, 12, 14), date(2027, 5, 1)):
            queue, chosen = priority_packet(self.research, self.pilot, self.records, self.approvals, day)
            self.assertEqual(chosen, [])
            self.assertTrue(all(r["action"] == "Refresh research before outreach" for r in queue))

    def test_drafts_request_two_scopes_no_recipient_guess(self):
        report = markdown(self.research, self.pilot, self.records, self.approvals, TODAY)
        self.assertIn("No messages sent", report)
        self.assertTrue(report.startswith("## First employer permission outreach\n\n"))
        _, selected = priority_packet(self.research, self.pilot, self.records, self.approvals, TODAY)
        self.assertEqual(report.count("— draft only"), len(selected))
        self.assertIn("separately scoped activities", report)
        self.assertIn("If separately authorized", report)
        self.assertIn("No contact address is assumed", report)
        self.assertIn("will not infer sponsorship", report)
        self.assertNotIn("@", report)

    def test_workflow_draft_is_offline_no_secrets(self):
        workflow = (Path(__file__).resolve().parents[1] / ".github/workflows/public-employer-pilot.yml").read_text()
        self.assertIn("python -m scripts.public_employer_outreach", workflow)
        self.assertNotIn("secrets.", workflow)
        self.assertIn("github.ref == 'refs/heads/main'", workflow)


if __name__ == "__main__":
    unittest.main()
