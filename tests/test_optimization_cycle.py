import unittest
from datetime import date, datetime, timezone
from unittest.mock import Mock, patch

from tracker import expansion, filters, top_matches, daily_digest, quota, sheet
from tracker.listing_urls import safe_listing
from tracker.verify_jobs import expired_at
from tracker.catalog import EXCLUDED
from requests.exceptions import ConnectionError

TODAY=date(2026,12,9)
NOW=datetime(2026,12,9,12,tzinfo=timezone.utc)

class OptimizationTests(unittest.TestCase):
    def test_expiry_requires_valid_date_or_aware_time(self):
        for value in ("2026-12-08","2026-12-09T00:00:00Z","2026-12-09T06:00:00-05:00"):
            self.assertTrue(expired_at(value,NOW),value)
        for value in ("2026-12-09","2026-12-08garbage","2026-12-08T00:00:00",
                      "2026-12-09T08:00:00-05:00","2026-12-09T12:00:00Z",None):
            self.assertFalse(expired_at(value,NOW),value)

    def test_catalog_expansion_stays_bounded(self):
        pool=expansion.candidate_pool()
        self.assertGreater(len(pool),len(expansion.CANDIDATES))
        self.assertEqual(len(pool),len({expansion.normalize(n) for n,t in pool}))
        self.assertEqual(len(pool),len({t.casefold() for n,t in pool}))
        self.assertFalse({n.casefold() for n,t in pool}&EXCLUDED)
        choices=expansion.pick([],{},NOW)
        self.assertEqual(len(choices),expansion.MAX_ATTEMPTS)
        name,token=choices[0]
        existing=[{"company":name,"ats_type":"greenhouse","board_token":token,"enabled":False}]
        self.assertNotIn((name,token),expansion.pick(existing,{},NOW))
        self.assertFalse(expansion.identity_ok(name,{"name":"Unrelated company"}))

    def job(self,key,stack):
        return {"job_key":key,"company":"Employer","title":"Software Engineer",
                "status":"Active","posted_date":TODAY.isoformat(),"tech_stack":stack,
                "job_url":"https://example.com/jobs/"+key,"role_type":"Backend"}

    def test_rank_ties_prefer_more_matched_skills_and_stable_key(self):
        rows=[self.job("z","React"),self.job("b","React, Java"),self.job("a","React, Java")]
        ordered=top_matches.build(rows,TODAY,{"react","java"})
        self.assertEqual([r[top_matches.HEADERS.index("job_key")] for r in ordered],["a","b","z"])
        self.assertEqual(top_matches.build(list(reversed(rows)),TODAY,{"react","java"}),ordered)

    def test_invalid_resume_years_ignored(self):
        row=dict(self.job("a","React"),experience_required="5 years (indexed)")
        for years in (float("nan"),float("inf"),-1):
            self.assertEqual(top_matches.rank(row,TODAY,{"react"},years),top_matches.rank(row,TODAY,{"react"}))

    def test_sponsorship_requires_unambiguous_statement(self):
        for description in ("We offer visa sponsorship for qualified candidates.",
                            "Visa sponsorship: Yes.","H-1B sponsorship available."):
            self.assertEqual(filters.sponsorship_status(description),"Available (stated)",description)
        for description in ("Visa sponsorship is available?",
                            "Visa sponsorship is available depending on eligibility.",
                            "Visa sponsorship is available but not guaranteed.",
                            "Visa sponsorship may be available.",
                            "Is visa sponsorship not available?"):
            self.assertEqual(filters.sponsorship_status(description),"Not specified",description)
        self.assertEqual(filters.sponsorship_status("Visa sponsorship: Yes. Visa sponsorship is not available."),"Not available")

    def test_transport_retry_is_only_for_repeatable_operations(self):
        self.assertTrue(quota.repeatable("get","https://example.com"))
        self.assertTrue(quota.repeatable("put","https://example.com"))
        self.assertFalse(quota.repeatable("post","https://example.com:append"))
        self.assertFalse(quota.repeatable("post","https://example.com:batchUpdate",{"requests":[{"addSheet":{}}]}))
        self.assertTrue(quota.repeatable("post","https://example.com:batchUpdate",{"requests":[{"repeatCell":{}}]}))
        client=quota.QuotaHTTPClient.__new__(quota.QuotaHTTPClient)
        client._last_request=None
        with patch.object(quota.HTTPClient,"request",side_effect=[ConnectionError(), "ok"]) as req, patch.object(quota.time,"sleep"):
            self.assertEqual(client.request("get","https://example.com"),"ok")
            self.assertEqual(req.call_count,2)
        with patch.object(quota.HTTPClient,"request",side_effect=ConnectionError()) as req, patch.object(quota.time,"sleep"):
            with self.assertRaises(ConnectionError):
                client.request("post","https://example.com:append")
            self.assertEqual(req.call_count,1)

    def test_url_validation_and_report_eligibility(self):
        for url in ("javascript:alert(1)","https://user:pass@example.com",
                    "https://example.com:bad/path","https://example.com/white space","https://example.com:1234/job"):
            self.assertFalse(safe_listing(url),url)
        self.assertTrue(safe_listing("https://example.com/job?search=a%20b"))
        valid=self.job("a","React")
        bad=dict(self.job("b","React"),job_url="javascript:bad")
        self.assertEqual(len(top_matches.build([valid,bad],TODAY,{"react"})),1)
        source=dict(valid,first_seen=NOW.isoformat())
        ranked=[dict(zip(top_matches.HEADERS,r)) for r in top_matches.build([valid],TODAY,{"react"})]
        self.assertEqual(len(daily_digest.build(ranked,{"a":source},NOW)),1)
        self.assertFalse(daily_digest.build(ranked,{"a":dict(source,job_url="https://example.com/new")},NOW))

if __name__=="__main__": unittest.main()
