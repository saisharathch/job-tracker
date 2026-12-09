import unittest
from datetime import date
from tracker import sheet, snapshot_reads


class EdgeMatchesTests(unittest.TestCase):
    def test_same_canonical_eligibility_and_posting_date(self):
        today=date(2026,12,8)
        headers=sheet.COMPANY_JOB_HEADERS
        def row(key, title="Software Engineer", posted="2026-12-08", status="Active", tracking="New", sponsorship=""):
            data={"company":"Acme","job_key":key,"title":title,"posted_date":posted,
                  "status":status,"tracking_status":tracking,"sponsorship":sponsorship}
            return [data.get(h,"") for h in headers]
        raw=[row("ok"),row("old",posted="2026-11-08"),row("senior",title="Staff Engineer"),
             row("applied",tracking="Applied"),row("closed",status="Closed"),
             row("no-sponsor",sponsorship="Not available")]
        snapshots={"Companies":(["Company"],[["Acme"]]),"Acme":(headers,raw),"Top Matches":(headers,raw)}
        result=snapshot_reads.edge_matches(snapshots,today)
        self.assertEqual([r["job_key"] for r in result["rows"]],["ok"])
        self.assertEqual(result["source"],"postgresql")
        self.assertEqual(snapshot_reads.match_values([headers,*raw],snapshot_reads.canonical_rows(snapshots),today),[headers,raw[0]])

    def test_missing_or_disabled_canonical_source_falls_back(self):
        self.assertIsNone(snapshot_reads.edge_matches({"Top Matches":(["job_key"],[])},date(2026,12,8)))
        self.assertIsNone(snapshot_reads.edge_matches({"Companies":(["Company"],[["Acme","","","","FALSE"]]),"Top Matches":(["company","job_key"],[])},date(2026,12,8)))
