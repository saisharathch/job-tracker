import unittest
from datetime import datetime, timezone
from tracker.company_directory import HEADERS, build, stamp

NOW = datetime(2026, 12, 9, 20, 0, tzinfo=timezone.utc)

def company(name, enabled=True, ats="greenhouse"):
    return dict(company=name, careers_url="https://example.com/careers", enabled=enabled, ats_type=ats)

def job(name, key, first, **overrides):
    return dict(company=name, job_key=key, first_seen=first, posted_date="2026-12-09",
                title="Software Engineer", status="Active", tracking_status="New", **overrides)

def directory(companies, jobs=(), audit=(), indexed_log=(), previous=(), read_names=("Acme", "Target")):
    rows = build(companies, {"Candidate Co": "", "Acme": ""}, {"Target": "https://example.com", "Other Index": ""},
                 jobs, read_names, audit, indexed_log, previous, NOW)
    return {r[0]:dict(zip(HEADERS,r)) for r in rows}

class DirectoryTests(unittest.TestCase):
    def test_registry_status_counts_and_exact_24_hour_window(self):
        rows = [
            job("Acme", "1", "2026-12-08 20:00"),
            job("Acme", "2", "2026-12-08 19:59"),
            {**job("Acme", "3", "2026-12-09 10:00"), "status":"Pending verification"},
            {**job("Acme", "4", "2026-12-09 10:00"), "tracking_status":"Applied"},
            {**job("Acme", "5", "2026-12-09 10:00"), "posted_date":"2026-10-01"},
            {**job("Acme", "6", "2026-12-09 10:00"), "sponsorship":"Not available"},
            job("Disabled", "7", "2026-12-09 10:00"),
            job("Acme", "8", "2026-12-09"),
            job("Acme", "9", "2026-12-10 01:00"),
            job("Acme", "1", "2026-12-08 20:00"),
        ]
        d = directory([company("Acme"),company("Disabled",False),company("Target",ats="indexed"),company("Missing tab")],rows)
        self.assertEqual(d["Acme"]["monitoring"],"Monitoring")
        self.assertEqual(d["Acme"]["available_jobs"],5)
        self.assertEqual(d["Acme"]["new_24h"],2)
        self.assertEqual(d["Acme"]["pending_verification"],1)
        self.assertEqual(d["Target"]["available_jobs"],0)
        self.assertEqual(d["Disabled"]["available_jobs"],"")
        self.assertEqual(d["Missing tab"]["available_jobs"],"")
        self.assertEqual(d["Candidate Co"]["monitoring"],"Candidate")
        self.assertEqual(d["Candidate Co"]["schedule"],"")
        self.assertEqual(d["Other Index"]["monitoring"],"Indexed target")
        self.assertEqual(d["Other Index"]["schedule"],"indexed")

    def test_failure_preserves_prior_success_and_cached_not_live(self):
        audit = [{"company":"Acme","ats":"greenhouse","run_utc":"2026-12-09 18:17",
                  "collection_status":"Error / partial","coverage_note":"Partial or unconfirmed coverage","error":"private URL"}]
        previous = [{"company":"Acme","last_attempt":"2026-12-09T15:17:00Z","last_success":"2026-12-09T15:17:00Z","source_status":"Search completed"}]
        logs = [{"company":"Target","last_attempt_utc":"2026-12-09T12:17:00Z","outcome":"Search OK"},
                {"company":"Target","last_attempt_utc":"2026-12-09T18:17:00Z","outcome":"Cached only"}]
        d=directory([company("Acme"),company("Target",ats="indexed")],audit=audit,indexed_log=logs,previous=previous)
        self.assertEqual(d["Acme"]["last_success"],"2026-12-09T15:17:00+00:00")
        self.assertEqual(d["Acme"]["source_status"],"Search error / partial")
        self.assertNotIn("private",str(d))
        self.assertEqual(d["Target"]["last_attempt"],"2026-12-09T12:17:00+00:00")

    def test_complete_empty_is_success_partial_is_not(self):
        audit = [{"company":"Acme","ats":"greenhouse","run_utc":"2026-12-09 18:17",
                  "collection_status":"No records returned","coverage_note":"Adapter marked complete; not independent website reconciliation"},
                 {"company":"Partial","ats":"workday","run_utc":"2026-12-09 18:17",
                  "collection_status":"Collected","coverage_note":"Partial or unconfirmed coverage"}]
        d=directory([company("Acme"),company("Partial")],audit=audit)
        self.assertEqual(d["Acme"]["last_success"],"2026-12-09T18:17:00+00:00")
        self.assertEqual(d["Partial"]["last_success"],"")
        self.assertEqual(d["Partial"]["source_status"],"Partial results")
        self.assertIsNone(stamp("2026-12-09"))
        self.assertIsNone(stamp("bad"))
