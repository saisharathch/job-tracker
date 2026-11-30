import unittest,json
from datetime import datetime,timezone
from tracker.verify_jobs import assess_page,choose,approved
NOW=datetime(2026,11,30,tzinfo=timezone.utc)
URL="https://careers.walmart.com/us/en/jobs/R-12345"
ROW={"job_key":"workday:walmart:R-12345","company":"Walmart","job_url":URL,"status":"Pending verification","tracking_status":"New","notes":"keep"}
def page(**kw):
    p={"@type":"JobPosting","identifier":{"value":"R-12345"},"title":"Senior Software Engineer","hiringOrganization":{"name":"Walmart"},"description":"Minimum qualifications: 5 years of software development experience. Java and Spring Boot. "+"Build and maintain scalable backend software services. "*7,"jobLocation":{"address":{"addressLocality":"Bentonville","addressRegion":"AR","addressCountry":"US"}},"datePosted":"2026-11-29"}
    p.update(kw)
    return '<script type="application/ld+json">'+json.dumps(p)+'</script>'
class VerificationTests(unittest.TestCase):
    def test_enrich(self):
        outcome,patch,evidence=assess_page(ROW,page(),NOW)
        self.assertIn("Description verified",outcome)
        self.assertIn("Java",patch["tech_stack"])
        self.assertEqual(patch["posted_date"],"2026-11-29")
        self.assertNotIn("status",patch)
        self.assertNotIn("notes",patch)
    def test_expired(self):
        self.assertEqual(assess_page(ROW,page(validThrough="2026-11-28"),NOW)[1],{"status":"Closed"})
    def test_wrong_id(self):
        self.assertFalse(assess_page(ROW,page(identifier={"value":"R-99999"}),NOW)[1])
    def test_no_sponsor(self):
        self.assertEqual(assess_page(ROW,page(description="Visa sponsorship is not available. "+"Build software using Java. "*20),NOW)[1]["status"],"Excluded")
    def test_unknown_page(self):
        self.assertFalse(assess_page(ROW,"access denied",NOW)[1])
    def test_queue(self):
        self.assertTrue(approved("Walmart",URL))
        self.assertFalse(approved("Walmart","https://example.com/jobs/R-12345"))
        self.assertEqual(len(choose([("Walmart",2,ROW)],{},NOW)),1)
        self.assertFalse(choose([("Walmart",2,dict(ROW,tracking_status="Applied"))],{},NOW))
if __name__=="__main__": unittest.main()
