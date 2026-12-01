import unittest
from datetime import date
from types import SimpleNamespace
from tracker.discovery_audit import build, date_state, review_rows

TODAY=date(2026,12,1)

class DiscoveryAuditTests(unittest.TestCase):
    def test_date_boundaries(self):
        for value,expected in [("2026-12-01","recent"),("2026-11-02","recent"),("2026-11-01","older"),("","unknown"),("2026-12-02","unknown")]:
            self.assertEqual(date_state(value,TODAY),expected)

    def test_counts_and_exclusions(self):
        a=SimpleNamespace(company="Example",key="a",title="Engineer",location="US",url="https://example.com/a")
        b=SimpleNamespace(company="Example",key="b",title="Manager",location="US",url="https://example.com/b")
        audit,excluded=build([{"company":"Example","ats_type":"greenhouse"}],[a,a,b],{"a":{"posted_date":""}},{"b":"Excluded seniority"},set(),["Example: incomplete"],"2026-12-01",TODAY)
        self.assertEqual(audit[0][3:11],["Error / partial",2,1,1,1,0,1,0])
        self.assertEqual(excluded[0][5],"Excluded seniority")

    def test_review_protects_application_history(self):
        base={"company":"Example","title":"Software Engineer","status":"Active","tracking_status":"New","posted_date":"","sponsorship":"Not specified"}
        rows=[dict(base,job_key="a"),dict(base,job_key="b",tracking_status="Applied"),dict(base,job_key="c",status="Closed"),dict(base,job_key="d",posted_date="2026-11-30"),dict(base,job_key="e",title="Staff Software Engineer"),dict(base,job_key="f",sponsorship="Not available")]
        self.assertEqual([r[10] for r in review_rows(rows,TODAY)],["a"])

if __name__=="__main__": unittest.main()
