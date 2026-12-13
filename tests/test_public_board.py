"""Synthetic tests: no live Sheets, external network, or deployment."""
from datetime import datetime, timezone, timedelta
import unittest

from tracker.public_board import load_sources, export_row, snapshot, reviewed_links, collection_evidence, verified_batches, prefix_board, review_current
from tracker.link_health import HEADERS as LINK_HEADERS
from tracker.discovery_audit import AUDIT_HEADERS

NOW = datetime(2026, 12, 10, 15, 0, tzinfo=timezone.utc)
APPROVAL = {"company": "Example", "source": "greenhouse",
            "listing_prefix": "https://job-boards.greenhouse.io/acme/jobs/",
            "careers_url": "https://careers.example.com/",
            "review": {"basis":"employer_permission", "reference":"synthetic-test-only",
                       "reviewed_on":"2026-12-01", "review_by":"2027-06-01"}}
ROW = {"company": "Example", "source": "greenhouse", "status": "Active",
       "missing_runs": "0", "last_seen": "2026-12-10 13:00",
       "posted_date": "2026-12-09", "job_url": "https://job-boards.greenhouse.io/acme/jobs/123",
       "title": "Software Engineer", "location": "Chicago, IL", "remote": "Yes",
       "salary": "$100,000 - $120,000/year", "employment_type": "full-time",
       "notes": "private", "job_key": "greenhouse:acme:123", "tracking_status": "Applied",
       "match_score": "99", "missing_resume_skills": "private", "match_reason": "private"}


class PublicBoardTests(unittest.TestCase):
    def test_exact_public_schema(self):
        job = export_row(ROW, APPROVAL, NOW)
        self.assertEqual(set(job), {"id", "company", "title", "location", "posted_date",
                                    "last_seen_at", "job_url", "careers_url", "remote",
                                    "employment_type", "salary", "skills", "sponsorship", "level"})
        self.assertNotIn("private", str(job))
        self.assertEqual(job["salary"], ROW["salary"])
        self.assertTrue(job["remote"])
        self.assertEqual(job, export_row(dict(ROW, notes="changed"), APPROVAL, NOW))

    def test_only_fixed_employer_evidence_is_public(self):
        job = export_row(dict(ROW, tech_stack="React, Java, React, Python*, private notes",
                              sponsorship="Available (stated)", seniority="Senior",
                              experience_required="private", missing_resume_skills="private"), APPROVAL, NOW)
        self.assertEqual(job["skills"], ["Java", "React"])
        self.assertEqual(job["sponsorship"], "stated")
        self.assertEqual(job["level"], "Senior")
        self.assertNotIn("private", str(job))
        unknown = export_row(dict(ROW, sponsorship="maybe", seniority="Mid"), APPROVAL, NOW)
        self.assertEqual((unknown["sponsorship"], unknown["level"]), ("", ""))

    def test_reject_unapproved_or_stale(self):
        for patch in ({"company": "Other"}, {"source": "other"}, {"status": "Closed"},
                      {"missing_runs": "1"}, {"last_seen": "2026-12-10 06:59"},
                      {"last_seen": "2026-12-10 15:01"}, {"posted_date": "2026-11-10"},
                      {"posted_date": "2026-12-11"}, {"posted_date": ""},
                      {"title": "Contact user@example.com"}, {"location": "<script>"}):
            with self.subTest(patch=patch):
                self.assertIsNone(export_row(dict(ROW, **patch), APPROVAL, NOW))

    def test_reject_unsafe_links(self):
        for url in ("https://careers.example.com.evil.test/jobs/123",
                    "https://careers.example.com/jobs/../private",
                    "https://careers.example.com/jobs/%2e%2e/private",
                    "https://careers.example.com/jobs/123?token=private",
                    "https://user@careers.example.com/jobs/123",
                    "http://careers.example.com/jobs/123",
                    "https://careers.example.com/jobs-other/123"):
            with self.subTest(url=url):
                self.assertIsNone(export_row(dict(ROW, job_url=url), APPROVAL, NOW))

    def test_optional_evidence(self):
        job = export_row(dict(ROW, salary="private notes", employment_type="unknown"), APPROVAL, NOW)
        self.assertEqual(job["salary"], "")
        self.assertEqual(job["employment_type"], "")

    def test_approval_fail_closed(self):
        for config in ({"sources": []}, {"sources": [dict(APPROVAL, review="")]},
                       {"sources": [APPROVAL, APPROVAL]},
                       {"sources": [dict(APPROVAL, listing_prefix="https://careers.example.com/")]}):
            with self.assertRaises(ValueError):
                load_sources(config)

    def test_native_prefix_and_structured_reviews(self):
        self.assertEqual(load_sources({"sources":[]}, allow_empty=True), {})
        self.assertEqual(prefix_board("greenhouse", APPROVAL["listing_prefix"]), "acme")
        valid=[("greenhouse","https://boards.greenhouse.io/acme/jobs/"),("lever","https://jobs.eu.lever.co/acme/"),
               ("ashby","https://jobs.ashbyhq.com/acme/"),("smartrecruiters","https://jobs.smartrecruiters.com/acme/")]
        for source,prefix in valid:
            self.assertEqual(prefix_board(source,prefix),"acme")
        for prefix in ("https://job-boards.greenhouse.io/acme/",
                       "https://job-boards.greenhouse.io/acme/jobs/123/",
                       "https://job-boards.greenhouse.io.evil.test/acme/jobs/"):
            self.assertIsNone(prefix_board("greenhouse",prefix))
        for patch in ({"basis":"unknown"},{"reference":"someone@example.test"},{"reviewed_on":"2026-02-30"},
                      {"review_by":"2029-01-01"},{"review_by":"2026-11-30"},{"basis":"published_terms"}):
            with self.subTest(patch=patch),self.assertRaises(ValueError):
                load_sources({"sources":[dict(APPROVAL,review=dict(APPROVAL["review"],**patch))]})
        self.assertTrue(review_current(APPROVAL["review"],NOW.date()))
        self.assertFalse(review_current(APPROVAL["review"],(NOW+timedelta(days=365)).date()))
        self.assertFalse(review_current(dict(APPROVAL["review"],reviewed_on="2026-12-11"),NOW.date()))
        for other in (dict(APPROVAL,company="example",listing_prefix="https://job-boards.greenhouse.io/other/jobs/"),
                      dict(APPROVAL,company="Other",listing_prefix="https://boards.greenhouse.io/acme/jobs/")):
            with self.assertRaises(ValueError):
                load_sources({"sources":[APPROVAL,other]})

    def test_batch_completeness_and_deduplication(self):
        sources = load_sources({"sources": [APPROVAL]})
        rows = [list(ROW), list(ROW.values()), list(ROW.values())]
        self.assertEqual(len(snapshot(sources, [("Example", rows)], NOW)["jobs"]), 1)
        with self.assertRaises(ValueError):
            snapshot(sources, [], NOW)
        with self.assertRaises(ValueError):
            snapshot(sources, [("Other", rows)], NOW)
        with self.assertRaises(ValueError):
            snapshot(sources, [("Example", [["notes"], ["private"]])], NOW)

    def test_recent_exact_link_hold_and_expiry(self):
        url = ROW["job_url"]
        report = [LINK_HEADERS, ["private", "Example", url, NOW.isoformat(),
                                 "Review repeated missing", "2", (NOW+timedelta(days=1)).isoformat()]]
        held = reviewed_links(report, NOW)
        sources = load_sources({"sources": [APPROVAL]})
        rows = [list(ROW), list(ROW.values())]
        self.assertEqual(snapshot(sources, [("Example", rows)], NOW, held)["jobs"], [])
        self.assertEqual(reviewed_links(report, NOW+timedelta(days=3)), set())
        self.assertEqual(len(snapshot(sources, [("Example", rows)], NOW, {("private", url+"/other")})["jobs"]), 1)

    def test_dedup_keeps_earliest_posting_and_freshest_observation(self):
        later = dict(ROW, posted_date="2026-12-10", last_seen="2026-12-10 14:00")
        sources = load_sources({"sources": [APPROVAL]})
        def produce(rows):
            return snapshot(sources, [("Example", [list(ROW), *[list(r.values()) for r in rows]])], NOW)
        first = produce([ROW, later])
        self.assertEqual(first, produce([later, ROW]))
        self.assertEqual(first["jobs"][0]["posted_date"], ROW["posted_date"])
        self.assertEqual(first["jobs"][0]["last_seen_at"], "2026-12-10T14:00:00+00:00")

    def test_native_tracking_removal_requires_board_and_requisition_identity(self):
        approval = dict(APPROVAL, listing_prefix="https://job-boards.greenhouse.io/acme/jobs/")
        row = dict(ROW, job_key="greenhouse:acme:123", job_url=approval["listing_prefix"]+"123?gh_src=test")
        self.assertEqual(export_row(row, approval, NOW)["job_url"], approval["listing_prefix"]+"123")
        self.assertIsNone(export_row(dict(row, job_key="greenhouse:acme:456"), approval, NOW))

    def test_native_url_mismatching_exact_key_without_query_is_rejected(self):
        approval = dict(APPROVAL, listing_prefix="https://job-boards.greenhouse.io/acme/jobs/")
        row = dict(ROW, job_key="greenhouse:acme:456", job_url=approval["listing_prefix"]+"123")
        self.assertIsNone(export_row(row, approval, NOW))

    def test_held_url_cannot_reappear_under_duplicate_key(self):
        sources = load_sources({"sources": [APPROVAL]})
        alias = dict(ROW, job_key="another-key")
        rows = [list(ROW), list(ROW.values()), list(alias.values())]
        self.assertEqual(snapshot(sources, [("Example", rows)], NOW, {("old-key", ROW["job_url"])})["jobs"], [])


REGISTRY = {"company":"Example", "enabled":True, "ats_type":"greenhouse", "board_token":"acme"}
NATIVE_APPROVAL = dict(APPROVAL, listing_prefix="https://job-boards.greenhouse.io/acme/jobs/")
NATIVE_ROW = dict(ROW, job_key="greenhouse:acme:123", job_url=NATIVE_APPROVAL["listing_prefix"]+"123")
SOURCES = {"Example": NATIVE_APPROVAL}


def audit_row(**changes):
    value = {"company":"Example", "ats":"greenhouse", "run_utc":ROW["last_seen"],
             "collection_status":"Collected",
             "coverage_note":"Adapter marked complete; not independent website reconciliation", "error":""}
    value.update(changes)
    return [value.get(h, "") for h in AUDIT_HEADERS]


class PublicCollectionEvidenceTests(unittest.TestCase):
    def test_current_complete_evidence_and_exact_generation(self):
        ready, counts = collection_evidence(SOURCES, [REGISTRY], [AUDIT_HEADERS, audit_row()], NOW)
        self.assertEqual(counts["ready"], 1)
        rows = [list(NATIVE_ROW), list(NATIVE_ROW.values())]
        for patch in ({"last_seen":"2026-12-10 12:00"}, {"last_seen":"2026-12-10 14:00"},
                      {"job_key":"greenhouse:other:123"}, {"job_key":"greenhouse:acme:456"},
                      {"source":"lever"}, {"job_url":"https://careers.example.com/jobs/123"}):
            rows.append(list(dict(NATIVE_ROW, **patch).values()))
        data = snapshot(SOURCES, verified_batches([("Example", rows)], ready, counts), NOW)
        self.assertEqual(len(data["jobs"]), 1)
        self.assertEqual(data["jobs"][0]["job_url"], NATIVE_ROW["job_url"])
        self.assertEqual(counts["rows_without_current_evidence"], 6)
        self.assertNotIn("private", str(data))

    def test_expired_or_future_review_and_wrong_board_withheld(self):
        for review in (dict(NATIVE_APPROVAL["review"],review_by="2026-12-09"),
                       dict(NATIVE_APPROVAL["review"],reviewed_on="2026-12-11")):
            ready, counts = collection_evidence({"Example":dict(NATIVE_APPROVAL,review=review)},
                                                [REGISTRY], [AUDIT_HEADERS,audit_row()], NOW)
            self.assertFalse(ready)
            self.assertEqual(counts["review_not_current"],1)
        ready, counts = collection_evidence(SOURCES, [dict(REGISTRY,board_token="other")],
                                            [AUDIT_HEADERS,audit_row()], NOW)
        self.assertFalse(ready)
        self.assertEqual(counts["prefix_board_mismatch"],1)

    def test_no_complete_recent_run_withholds_source(self):
        for patch in ({"collection_status":"Error / partial"}, {"coverage_note":"Partial or unconfirmed coverage"},
                      {"run_utc":"2026-12-10 06:59"}, {"run_utc":"2026-12-10 15:01"},
                      {"error":"private error details"}, {"ats":"lever"}):
            with self.subTest(patch=patch):
                ready, counts = collection_evidence(SOURCES, [REGISTRY], [AUDIT_HEADERS, audit_row(**patch)], NOW)
                self.assertEqual(ready, {})
                self.assertEqual(counts["no_current_complete_run"], 1)
                data = snapshot(SOURCES, verified_batches([("Example", [list(NATIVE_ROW), list(NATIVE_ROW.values())])], ready, counts), NOW)
                self.assertEqual(data["jobs"], [])

    def test_disabled_mismatch_or_duplicate_source_is_held(self):
        for registry, rows in (([dict(REGISTRY, enabled=False)], [audit_row()]),
                               ([dict(REGISTRY, ats_type="lever")], [audit_row()]),
                               ([REGISTRY, REGISTRY], [audit_row()]),
                               ([REGISTRY], [audit_row(), audit_row()])):
            ready, _ = collection_evidence(SOURCES, registry, [AUDIT_HEADERS,*rows], NOW)
            self.assertEqual(ready, {})

    def test_indexed_cached_sources_are_not_treated_as_current(self):
        indexed = {"Example": dict(NATIVE_APPROVAL, source="tavily-index")}
        ready, counts = collection_evidence(indexed, [dict(REGISTRY, ats_type="indexed")], [AUDIT_HEADERS, audit_row()], NOW)
        self.assertEqual(ready, {})
        self.assertEqual(counts["unsupported"], 1)
        with self.assertRaises(ValueError):
            collection_evidence(SOURCES, [REGISTRY], [["company"]], NOW)

    def test_no_records_returned_is_complete_without_old_rows(self):
        ready, counts = collection_evidence(SOURCES, [REGISTRY], [AUDIT_HEADERS, audit_row(collection_status="No records returned")], NOW)
        # A complete empty board cannot revive rows, even with the same minute.
        self.assertEqual(counts["complete_empty"], 1)
        old = dict(NATIVE_ROW)
        data = snapshot(SOURCES, verified_batches([("Example", [list(old), list(old.values())])], ready, counts), NOW)
        self.assertEqual(data["jobs"], [])
