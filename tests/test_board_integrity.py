import unittest
from types import SimpleNamespace
from tracker.board_integrity import parse_board, complete_board, BoardBatch
from tracker.onboard import onboard
from tracker.expansion import validate_jobs
from tracker.sheet import plan_changes


def record(jid="1", **changes):
    return {"id": jid, "title": "Software Engineer", "url": "https://jobs.example.com/1",
            "description": "Full requirements", "location": "Austin, TX", **changes}


def parse(row):
    return SimpleNamespace(id=str(row["id"]), title=row["title"], url=row["url"],
                           description=row["description"], location=row["location"],
                           department="", salary="", posted="", ats="greenhouse", token="acme")


class BoardIntegrityTests(unittest.TestCase):
    def test_complete_board_and_empty_board(self):
        batch = parse_board([record()], parse, reported_total=1)
        self.assertTrue(complete_board(batch))
        self.assertEqual(batch.issues, {})
        self.assertTrue(parse_board([], parse, reported_total=0).complete)
        # No empty response authorizes missing-job closure or onboarding.
        self.assertFalse(complete_board(parse_board([], parse)))

    def test_partial_retains_valid_jobs_but_never_authorizes_closure(self):
        entries = [record(), record("2", description=""), record(None), {"id":"3"}, "bad",
                   record("4", url="javascript:bad")]
        batch = parse_board(entries, parse, reported_total=20)
        self.assertEqual([j.id for j in batch], ["1"])
        self.assertFalse(complete_board(batch))
        self.assertEqual(batch.issues, {"reported_total_mismatch":1,"incomplete_record":2,
                                        "missing_identity":1,"malformed_record":2})
        existing = [(2, {"job_key":"greenhouse:acme:missing","company":"Acme","status":"Active","missing_runs":1})]
        updates, _, stats = plan_changes(existing, {}, {"Acme"} if complete_board(batch) else set(),
                                         "2026-12-09 12:00")
        self.assertEqual(updates, [])
        self.assertEqual(stats["closed"], 0)

    def test_duplicates_preserve_conflicting_exclusion_evidence(self):
        batch = parse_board([record(), record(description="Visa sponsorship is not available.")], parse)
        self.assertEqual(len(batch), 2)
        self.assertEqual(batch.issues["duplicate_identity"], 1)
        self.assertFalse(complete_board(batch))
        self.assertIn("not available", batch[1].description)

    def test_bad_envelopes_totals_and_identity(self):
        for entries in (None, {}, "not a list", [record(None)], [record(True)], [record(" ")]):
            with self.subTest(entries=entries), self.assertRaises(ValueError):
                parse_board(entries, parse)
        for total in (True, 1.5, -1, "unknown"):
            with self.subTest(total=total):
                self.assertFalse(complete_board(parse_board([record()], parse, reported_total=total)))

    def test_unlisted_ashby_rows_do_not_mark_partial(self):
        entries = [record(), {"isListed": False}]
        batch = parse_board(entries, parse, hidden=lambda j: j.get("isListed") is False)
        self.assertTrue(complete_board(batch))
        self.assertEqual(len(batch), 1)

    def test_partial_board_cannot_be_onboarded(self):
        class Sheet:
            def append_rows(self, *args, **kwargs):
                raise AssertionError("Partial board was enabled")
        batch = BoardBatch([parse(record())], {"reported_total_mismatch":1})
        self.assertEqual(onboard(Sheet(), lambda *args: batch, []), {})
        self.assertFalse(validate_jobs(batch, "acme"))
        self.assertTrue(validate_jobs(BoardBatch([parse(record())]), "acme"))

    def test_url_validation_rejects_credentials_and_non_https(self):
        for url in ("https://", "https://user:pass@example.com/job", "http://example.com/job", "https://[bad"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                parse_board([record(url=url)], parse)


if __name__ == "__main__":
    unittest.main()
