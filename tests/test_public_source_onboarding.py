"""Offline public source pilot, never a permission or listing determination."""
from copy import deepcopy
from datetime import date
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from scripts.public_source_onboarding import (
    APPROVALS, candidate_batches, candidate_inventory, draft_batch, identity,
    review_state, select_batch, summary, validate_proposal, write_draft,
)
from tracker.public_board import load_sources

TODAY = date(2026, 12, 14)
ROOT = Path(__file__).resolve().parents[1]


def reviewed(candidate, start="2026-12-01", end="2027-06-01"):
    # Entirely synthetic evidence; never committed to the approval file.
    return dict(identity(candidate), review={"basis": "employer_permission",
                "reference": "synthetic-test-only", "reviewed_on": start, "review_by": end})


class PublicSourceOnboardingTests(unittest.TestCase):
    def setUp(self):
        self.candidates = candidate_inventory()
        self.first = self.candidates[0]

    def test_inventory_and_batches(self):
        batches = candidate_batches(self.candidates)
        self.assertEqual(len(self.candidates), 41)
        self.assertEqual(len(batches), 9)
        self.assertEqual([len(b) for b in batches], [5]*8+[1])
        self.assertEqual([x for b in batches for x in b], self.candidates)
        self.assertEqual(len({x["company"].casefold() for x in self.candidates}), 41)
        self.assertEqual(self.candidates, sorted(self.candidates, key=lambda x: x["company"].casefold()))
        for n in (0, -1, 10, True):
            with self.assertRaises(ValueError):
                select_batch(self.candidates, n)

    def test_drafts_are_not_approvals(self):
        draft = draft_batch(self.candidates, {}, TODAY, 1)
        self.assertEqual(len(draft["sources"]), 5)
        for entry in draft["sources"]:
            self.assertTrue(all(v == "" for v in entry["review"].values()))
        with self.assertRaises(ValueError):
            validate_proposal(draft, {}, self.candidates, TODAY)

    def test_valid_new_proposal_is_read_only(self):
        config = {"sources": [reviewed(self.first)]}
        saved = deepcopy(config)
        self.assertEqual(validate_proposal(config, {}, self.candidates, TODAY), 1)
        self.assertEqual(config, saved)

    def test_reject_wrong_identity_duplicates_and_over_cap(self):
        for field, value in (("company", "Unknown"), ("careers_url", "https://example.com/jobs"),
                             ("listing_prefix", "https://jobs.ashbyhq.com/other/")):
            entry = reviewed(self.first)
            entry[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                validate_proposal({"sources": [entry]}, {}, self.candidates, TODAY)
        for entries in ([reviewed(self.first)] * 2, [reviewed(c) for c in self.candidates[:6]]):
            with self.assertRaises(ValueError):
                validate_proposal({"sources": entries}, {}, self.candidates, TODAY)
        approvals = load_sources({"sources": [reviewed(self.first)]})
        with self.assertRaises(ValueError):
            validate_proposal({"sources": [reviewed(self.first)]}, approvals, self.candidates, TODAY)
        conflict = reviewed(self.first)
        conflict["company"] = "Different employer"
        self.assertEqual(review_state(self.first, load_sources({"sources": [conflict]}), TODAY),
                         "Board conflict — investigate")

    def test_review_state_and_expiry(self):
        name = self.first["company"]
        for start, end, state in (
            ("2026-12-01", "2027-06-01", "Current recorded review"),
            ("2026-12-01", "2027-01-13", "Current review — renewal due soon"),
            ("2026-12-01", "2026-12-13", "Expired review — renew"),
            ("2026-12-15", "2027-06-01", "Future review — withheld"),
        ):
            entry = reviewed(self.first, start, end)
            approvals = load_sources({"sources": [entry]})
            self.assertEqual(review_state(self.first, approvals, TODAY), state)
            self.assertNotIn(name, [e["company"] for e in draft_batch(self.candidates, approvals, TODAY, 1)["sources"]])
            if not state.startswith("Current"):
                with self.assertRaises(ValueError):
                    validate_proposal({"sources": [entry]}, {}, self.candidates, TODAY)
        entry = reviewed(self.first)
        entry["careers_url"] = "https://example.com/careers"
        self.assertEqual(review_state(self.first, {name: entry}, TODAY),
                         "Catalog identity mismatch — investigate")

    def test_summary_and_draft_do_not_leak_review_reference(self):
        approvals = load_sources({"sources": [reviewed(self.first)]})
        report = summary(self.candidates, approvals, TODAY, 1)
        self.assertIn("No employer was approved, enabled or published", report)
        self.assertNotIn("synthetic-test-only", report)
        self.assertNotIn("synthetic-test-only", json.dumps(draft_batch(self.candidates, approvals, TODAY, 1)))

    def test_exclusive_output_and_production_file_guard(self):
        original = APPROVALS.read_bytes()
        with TemporaryDirectory() as folder:
            path = Path(folder) / "draft.json"
            write_draft(path, {"sources": []})
            with self.assertRaises(FileExistsError):
                write_draft(path, {"sources": []})
            symlink = Path(folder) / "production.json"
            symlink.symlink_to(APPROVALS)
            with self.assertRaises(ValueError):
                write_draft(symlink, {"sources": []})
        with self.assertRaises(ValueError):
            write_draft(APPROVALS, {"sources": []})
        self.assertEqual(APPROVALS.read_bytes(), original)

    def test_cli_rejects_draft_and_preserves_config(self):
        original = APPROVALS.read_bytes()
        with TemporaryDirectory() as folder:
            draft = Path(folder) / "draft.json"
            result = subprocess.run([sys.executable, "-m", "scripts.public_source_onboarding",
                                     "--batch", "1", "--draft", str(draft)], cwd=ROOT,
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            result = subprocess.run([sys.executable, "-m", "scripts.public_source_onboarding",
                                     "--proposal", str(draft)], cwd=ROOT,
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
        self.assertEqual(APPROVALS.read_bytes(), original)

    def test_workflow_artifact_is_manual_and_read_only(self):
        workflow = (ROOT / ".github/workflows/public-source-review.yml").read_text()
        self.assertIn("runner.temp", workflow)
        self.assertIn("if: github.event_name == 'workflow_dispatch'", workflow)
        self.assertIn("retention-days: 7", workflow)
        self.assertIn("contents: read", workflow)
        self.assertNotIn("--proposal", workflow)


if __name__ == "__main__":
    unittest.main()
