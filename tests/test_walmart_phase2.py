import unittest
from tracker.walmart_phase2 import evaluate, run

URL="https://careers.walmart.com/us/en/jobs/R-123"
def item(title="(USA) Senior Software Engineer",text="Minimum qualifications: 8 years of software development experience.",url=URL):
    return {"title":title,"content":text,"url":url}

class Phase2Tests(unittest.TestCase):
    def test_usa_title(self):
        row=evaluate(URL,[item()])
        self.assertTrue(row["status"].startswith("Preliminary"))
        self.assertFalse(row["live_verified"])
    def test_roles(self):
        for title in ("Software Engineer Intern","Data Engineer","Staff Software Engineer","Principal Software Engineer"):
            self.assertTrue(evaluate(URL,[item(title)])["exclusion_reason"])
    def test_experience(self):
        self.assertTrue(evaluate(URL,[item(text="Minimum qualifications: 10 years of software development experience.")])["exclusion_reason"])
        self.assertFalse(evaluate(URL,[item(text="Minimum qualifications: 8 years of experience.\nPreferred qualifications: 12 years of experience.")])["exclusion_reason"])
    def test_ambiguous(self):
        row=evaluate(URL,[item(text="5 years of software experience.\n10 years of development experience.")])
        self.assertEqual(row["status"],"Pending experience verification")
    def test_location(self):
        self.assertTrue(evaluate(URL,[item("Software Engineer","Primary Location: Bengaluru, India")])["exclusion_reason"])
        self.assertEqual(evaluate(URL,[item("Software Engineer","Remote")])["status"],"Pending location verification")
    def test_sponsor(self):
        self.assertTrue(evaluate(URL,[item(),item(text="Visa sponsorship is not available.")])["exclusion_reason"])
    def test_enrichment_identity(self):
        def fake(key,query):
            return [item()] if "R-123" not in query else [item(text="Visa sponsorship is not available.",url=URL.replace("123","456"))]
        report=run("test",1,1,searcher=fake)
        self.assertEqual(report["summary"]["searches_completed"],2)
        self.assertEqual(len(report["jobs"]),1)
        self.assertFalse(report["jobs"][0]["exclusion_reason"])
    def test_budget(self):
        with self.assertRaises(ValueError): run("test",14,11)
    def test_rate_limit(self):
        def fake(key,query): raise RuntimeError("Tavily HTTP 429; stopped without retry")
        report=run("test",12,12,searcher=fake)
        self.assertEqual(report["summary"]["searches_attempted"],1)
        self.assertIn("429",report["summary"]["error"])
    def test_unknown_experience(self):
        self.assertEqual(evaluate(URL,[item(text="Build software.")])["status"],"Pending experience verification")

if __name__=="__main__": unittest.main()
