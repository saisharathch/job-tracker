import unittest
from tracker.walmart_tavily import canonical, collect, evaluate

def item(title="Senior Software Engineer",content="Primary Location: Bentonville, AR\nMinimum qualifications: 5 years of software development experience.",url="https://careers.walmart.com/us/en/jobs/R-123"):
    return dict(title=title,content=content,url=url)

class PilotTests(unittest.TestCase):
    def test_official_only(self):
        self.assertFalse(canonical("https://careers.walmart.com.example.org/us/en/jobs/R-123"))
        self.assertFalse(canonical("https://careers.walmart.com/us/en/results"))
        self.assertEqual(canonical("https://careers.walmart.com/us/en/jobs/R-123?x=1"),item()["url"])
    def test_title(self):
        for level in ("Staff","Distinguished","Principal","Lead"):
            self.assertEqual(evaluate(item(title=level+" Software Engineer"))["status"],"Excluded: seniority")
    def test_experience(self):
        self.assertIn("exceeds",evaluate(item(content="Minimum qualifications: 10 years of software engineering experience."))["status"])
    def test_sponsorship(self):
        self.assertIn("no sponsorship",evaluate(item(content="Visa sponsorship is not available."))["status"])
    def test_unverified(self):
        self.assertTrue(evaluate(item())["status"].startswith("Pending"))
    def test_dedupe(self):
        rows=collect([item(),item(content="Visa sponsorship is not available.")])
        self.assertEqual(len(rows),1)
        self.assertIn("no sponsorship",rows[0]["status"])
    def test_non_us(self):
        self.assertIn("non-US",evaluate(item(content="Primary Location: Bengaluru, India"))["status"])
    def test_closed(self):
        self.assertIn("closed",evaluate(item(content="This job is no longer available."))["status"])
    def test_ambiguous_experience(self):
        self.assertIn("ambiguous",evaluate(item(content="Primary Location: Bentonville, AR\nMinimum qualifications: 5 years of development experience.\n10 years of engineering experience."))["status"])

if __name__=="__main__": unittest.main()
