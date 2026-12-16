"""Offline regression of partial outcomes, closure safety and mirror health."""
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import production_checks
from tracker.collection_outcome import collection_state, finish_collection, source_hold
from tracker.sheet import plan_changes
from tracker.discovery_audit import build
from tracker.onboard import onboard

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 16, 12, tzinfo=timezone.utc)


class CollectionReliabilityTests(unittest.TestCase):
    def test_upgrade_hold_is_identity_specific(self):
        self.assertIn("Ashby", source_hold("Upgrade", "greenhouse", "upgrade"))
        self.assertTrue(source_hold("UPGRADE", "greenhouse", "Upgrade"))
        self.assertIsNone(source_hold("Upgrade", "ashby", "upgrade"))
        self.assertIsNone(source_hold("Another", "greenhouse", "upgrade"))
        self.assertIsNone(source_hold("Upgrade", "greenhouse", None))

    def test_batch_onboarding_does_not_retry_legacy_upgrade(self):
        # Only Upgrade is pending; no other board should be queried.
        from tracker.onboard import BATCH
        existing = [{"company": n, "ats_type": "greenhouse", "board_token": t}
                    for n, t in BATCH if n != "Upgrade"]
        with patch("tracker.onboard.pending_rows", return_value=[("Upgrade", "upgrade")]):
            from unittest.mock import Mock
            ws, fetch = Mock(), Mock(side_effect=AssertionError("unexpected HTTP"))
            self.assertEqual(onboard(ws, fetch, existing), {})
            fetch.assert_not_called()
            ws.append_rows.assert_not_called()

    def test_outcome_requires_real_observation_and_complete_peer_for_partial(self):
        self.assertEqual(collection_state([], {"Healthy"}, {"Healthy"}), "complete")
        self.assertEqual(collection_state(["Upgrade error"], {"Healthy"}, {"Healthy"}), "partial")
        self.assertEqual(collection_state(["Upgrade error"], {"Partial"}, set()), "failed")
        self.assertEqual(collection_state(["Upgrade error"], {"Partial"}, {"Unobserved"}), "failed")
        self.assertEqual(collection_state([], set(), {"Indexed placeholder"}), "failed")

    def test_checkpoint_and_exit_status(self):
        with TemporaryDirectory() as tmp:
            output = Path(tmp) / "output"
            with patch.dict("os.environ", {"GITHUB_OUTPUT": str(output)}):
                self.assertEqual(finish_collection([], {"Healthy"}, {"Healthy"}), "complete")
                self.assertEqual(output.read_text(), "snapshot_state=complete\n")
                output.unlink()
                with self.assertRaises(RuntimeError):
                    finish_collection(["Upgrade: withheld"], {"Healthy"}, {"Healthy"})
                self.assertEqual(output.read_text(), "snapshot_state=partial\n")
                output.unlink()
                self.assertEqual(finish_collection(["Upgrade: withheld"], {"Healthy"}, {"Healthy"}, defer_partial=True), "partial")
                self.assertEqual(output.read_text(), "snapshot_state=partial\n")
                output.unlink()
                with self.assertRaises(RuntimeError):
                    finish_collection(["No usable responses"], set(), set(), defer_partial=True)
                self.assertFalse(output.exists())
                with self.assertRaises(RuntimeError):
                    finish_collection(["Partial only"], {"Partial"}, set())
                self.assertFalse(output.exists())

    def test_partial_deferral_requires_workflow_output(self):
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(RuntimeError):
                finish_collection(["source failed"], {"Healthy"}, {"Healthy"}, defer_partial=True)

    def test_failed_company_not_closed_or_freshened(self):
        old = {"job_key": "greenhouse:upgrade:123", "company": "Upgrade",
               "source": "greenhouse", "status": "Active", "missing_runs": "1",
               "last_seen": "2026-12-15 01:00", "tracking_status": "Applied"}
        healthy = dict(old, job_key="greenhouse:healthy:456", company="Healthy")
        updated, _, counts = plan_changes([(2, old), (3, healthy)], {}, {"Healthy"},
                                            "2026-12-16 12:00", close_after=2)
        self.assertEqual([row for row, _ in updated], [3])
        self.assertEqual(counts["closed"], 1)
        self.assertEqual(old["missing_runs"], "1")
        self.assertEqual(old["last_seen"], "2026-12-15 01:00")
        self.assertEqual(old["tracking_status"], "Applied")

    def test_error_audit_is_not_complete_collection(self):
        audit, _ = build([{"company": "Upgrade", "ats_type": "greenhouse"}], [],
                         {}, {}, set(), ["Upgrade: " + source_hold("Upgrade", "greenhouse", "upgrade")],
                         "2026-12-16 12:00", NOW.date())
        self.assertEqual(audit[0][3], "Error / partial")
        self.assertEqual(audit[0][12], "Partial or unconfirmed coverage")

    def test_checkpoint_after_writes_and_bad_source_never_fetched(self):
        main = (ROOT / "tracker/main.py").read_text()
        run = main.split("def run(", 1)[1]
        checkpoint = run.index("finish_collection(errors, {j.company for j in all_jobs}, complete, defer_partial=defer_partial)")
        for write in ("sheet.update_company_tabs(", "publish_collection(sh", "capture(sh",
                      "walmart_incremental.save(", "log_ws.append_row("):
            self.assertLess(run.index(write), checkpoint)
        fetch = main.split("def fetch_company(", 1)[1].split("def run(", 1)[0]
        self.assertLess(fetch.index("source_hold("), fetch.index("jobs = fetch_jobs("))
        self.assertIn('errors.append(f"{c[\'company\']}: Partial ATS response', run)

    def test_workflow_has_guarded_recovery_and_public_fail_closed(self):
        workflow = (ROOT / ".github/workflows/ats.yml").read_text()
        checkpoint = workflow.split("id: mirror_checkpoint", 1)[1].split("- name: Preserve collector failure status", 1)[0]
        self.assertIn("success()", checkpoint)
        self.assertIn("steps.report_quality.outcome == 'success'", checkpoint)
        self.assertIn("steps.collector.outcome == 'success'", checkpoint)
        self.assertIn("steps.collector.outputs.snapshot_state == 'partial'", checkpoint)
        self.assertNotIn("continue-on-error:", workflow)
        self.assertIn("--defer-partial-failure", workflow)
        final = workflow.split("- name: Preserve collector failure status", 1)[1].split("\n  mirror:", 1)[0]
        self.assertIn("steps.collector.outcome != 'success'", final)
        self.assertIn("exit 1", final)
        mirror = workflow.split("\n  mirror:", 1)[1].split("\n  public_board:", 1)[0]
        self.assertIn("!cancelled()", mirror)
        self.assertIn("needs.run.outputs.mirror_ready == 'true'", mirror)
        self.assertIn("needs.run.result == 'failure'", mirror)
        public = workflow.split("\n  public_board:", 1)[1]
        self.assertIn("success()", public)
        self.assertIn("needs.run.outputs.mirror_ready == 'true'", public)
        self.assertIn("vars.PUBLIC_BOARD_LISTINGS_ENABLED == 'true'", public)


class MirrorHealthTests(unittest.TestCase):
    def run_metadata(self, conclusion="failure", age=1):
        stamp = (NOW - timedelta(hours=age)).isoformat()
        return {"id": 123, "head_branch": "main", "path": ".github/workflows/ats.yml",
                "status": "completed", "conclusion": conclusion,
                "updated_at": stamp, "created_at": stamp}

    def response(self, job="success", step="success", age=1, name="Import and validate Sheets snapshots"):
        return 200, "json", json.dumps({"jobs": [{"conclusion": job, "steps": [{
            "name": name, "conclusion": step, "completed_at": (NOW-timedelta(hours=age)).isoformat()
        }]}]}).encode()

    def test_successful_mirror_in_failed_parent_counts_but_collector_does_not(self):
        run = self.run_metadata()
        with patch.object(production_checks, "read", return_value=self.response()):
            self.assertTrue(production_checks.recent_mirror(run, "test", NOW))
        with patch.object(production_checks, "datetime") as clock:
            clock.now.return_value = NOW
            clock.fromisoformat.side_effect = datetime.fromisoformat
            with patch.object(production_checks, "read", side_effect=[
                (200, "json", json.dumps(run).encode()), self.response()
            ]):
                self.assertEqual(production_checks.collector_status("test", "123"), (False, True))

    def test_failed_stale_or_skipped_mirror_does_not_count(self):
        run = self.run_metadata()
        for result in (self.response(job="failure"), self.response(step="skipped"),
                       self.response(age=9), self.response(name="Other step"), (403, "", b"")):
            with patch.object(production_checks, "read", return_value=result):
                self.assertFalse(production_checks.recent_mirror(run, "test", NOW))
        with patch.object(production_checks, "read") as read:
            for invalid in (dict(run, conclusion="cancelled"), dict(run, status="in_progress"),
                            self.run_metadata(age=9)):
                self.assertFalse(production_checks.recent_mirror(invalid, "test", NOW))
            read.assert_not_called()


if __name__ == "__main__":
    unittest.main()
