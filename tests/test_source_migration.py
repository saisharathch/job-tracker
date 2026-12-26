import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from tracker.board_integrity import BoardBatch
from tracker.collection_outcome import source_hold
from tracker.source_migration import (migrate, replacement, retired_prefixes,
                                      failure_message, migration_conflict, UPGRADE_URL)
from tracker.sheet import plan_changes
from tracker.catalog import rows
from tracker.expansion import candidate_pool, pick
from datetime import datetime, timezone


def old():
    return {"company": "Upgrade", "ats_type": "greenhouse", "board_token": "upgrade",
            "careers_url": "https://job-boards.greenhouse.io/upgrade", "row": 2, "enabled": True}


def job(**kwargs):
    data = dict(company="Upgrade", ats="ashby", token="upgrade", id="abc",
                key="ashby:upgrade:abc", title="Engineer", description="Full description",
                url=UPGRADE_URL + "/abc")
    return SimpleNamespace(**(data | kwargs))


class MigrationTests(unittest.TestCase):
    def test_verified_replacement_does_not_change_key(self):
        row = old()
        fetch = Mock(return_value=BoardBatch([job()]))
        result = migrate(row, fetch)
        fetch.assert_called_once_with("ashby", "upgrade", "Upgrade")
        self.assertEqual(result[0].key, "ashby:upgrade:abc")
        self.assertEqual(row["careers_url"], UPGRADE_URL)
        self.assertEqual(row["ats_type"], "ashby")
        self.assertIsNone(migrate(row, fetch))  # idempotent
        self.assertEqual(fetch.call_count, 1)

    def test_no_migration_on_partial_empty_duplicate_or_wrong_identity(self):
        for response in ([], BoardBatch([job()], {"malformed": 1}),
                         [job(), job()], [job(company="Other")], [job(ats="greenhouse")],
                         [job(url="https://example.org/upgrade/abc")],
                         [job(url="https://jobs.ashbyhq.com/other/abc")], [job(description="")]):
            row = old()
            with self.assertRaises(ValueError):
                migrate(row, Mock(return_value=response))
            self.assertEqual(row, old())

    def test_network_failure_keeps_old_configuration(self):
        row = old()
        with self.assertRaises(RuntimeError):
            migrate(row, Mock(side_effect=RuntimeError("network")))
        self.assertEqual(row, old())

    def test_only_exact_source_and_no_duplicate_registration(self):
        self.assertIsNone(replacement("Other", "greenhouse", "upgrade"))
        self.assertIsNone(replacement("Upgrade", "greenhouse", "other"))
        row = old()
        self.assertFalse(migration_conflict(row, [row]))
        self.assertTrue(migration_conflict(row, [row, dict(row, row=3, enabled=False)]))
        self.assertTrue(migration_conflict(row, [row, dict(row, row=3, company="Alias", ats_type="ashby")]))

    def test_legacy_rows_pending_without_faking_closure_or_freshness(self):
        row = {"job_key": "greenhouse:upgrade:123", "company": "Upgrade", "source": "greenhouse",
               "status": "Active", "last_seen": "2026-12-01 10:00", "missing_runs": "1",
               "tracking_status": "Applied", "notes": "Interview"}
        new = dict(row, job_key="ashby:upgrade:abc", source="ashby", tracking_status="New", notes="")
        scope = retired_prefixes("Upgrade", "ashby", "upgrade")
        updates, appends, stats = plan_changes([(2, row)], {new["job_key"]: new}, {"Upgrade"},
                                               "2026-12-25 10:00", close_after=2, retired_prefixes=scope)
        self.assertEqual(updates, [(2, dict(row, status="Pending verification"))])
        self.assertEqual(stats["closed"], 0)
        self.assertEqual(appends[0]["job_key"], new["job_key"])
        self.assertEqual(appends[0]["tracking_status"], "New")
        self.assertEqual(plan_changes(updates, {}, {"Upgrade"}, "2026-12-26 10:00",
                                      retired_prefixes=scope)[0], [])
        self.assertEqual(plan_changes([(2, row)], {}, set(), "2026-12-25 10:00",
                                      retired_prefixes=scope)[0], [])

    def test_new_provider_can_close_its_own_missing_rows(self):
        row = {"job_key": "ashby:upgrade:abc", "company": "Upgrade", "source": "ashby",
               "status": "Active", "missing_runs": "1"}
        updates, _, stats = plan_changes([(2, row)], {}, {"Upgrade"}, "2026-12-25 10:00",
                                         close_after=2, retired_prefixes=retired_prefixes("Upgrade", "ashby", "upgrade"))
        self.assertEqual(updates[0][1]["status"], "Closed")
        self.assertEqual(stats["closed"], 1)

    def test_coursera_hold_and_catalog_do_not_reenroll_old_board(self):
        self.assertIn("unverified", source_hold("Coursera", "greenhouse", "coursera"))
        self.assertIsNone(source_hold("Other", "greenhouse", "coursera"))
        catalog = {r[0]: r for r in rows()}
        self.assertEqual(catalog["Upgrade"][2:5], ["ashby", "upgrade", "FALSE"])
        self.assertEqual(catalog["Coursera"][2:5], ["", "", "FALSE"])
        self.assertNotIn(("Coursera", "coursera"), candidate_pool())

    def test_http_diagnostics_do_not_leak_payload(self):
        exc = RuntimeError("private payload")
        exc.response = SimpleNamespace(status_code=404)
        self.assertIn("404", failure_message(exc))
        self.assertNotIn("private payload", failure_message(exc))


if __name__ == "__main__":
    unittest.main()
