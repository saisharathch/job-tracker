import unittest
from datetime import datetime, timezone, timedelta
from tracker.walmart_promotion import parse_review
from tracker.walmart_incremental import prioritize
TOKEN="https://walmart.wd504.myworkdayjobs.com/WalmartExternal"
NOW=datetime(2026,11,29,tzinfo=timezone.utc)
def row():
    return ["https://careers.walmart.com/us/en/jobs/R-123","Senior Software Engineer","Bentonville, AR","Minimum qualifications: 5 years of software engineering experience.\n"+"Build Java and React applications and maintain production services. "*5,"2026-11-28","TRUE",NOW.isoformat()]
class PromotionTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(parse_review(row(),TOKEN,NOW).id,"R-123")
    def test_unverified(self):
        r=row();r[5]="FALSE"
        self.assertIsNone(parse_review(r,TOKEN,NOW))
    def test_stale(self):
        r=row();r[6]=(NOW-timedelta(days=2)).isoformat()
        self.assertIsNone(parse_review(r,TOKEN,NOW))
    def test_experience(self):
        r=row();r[3]=r[3].replace("5 years","10 years")
        self.assertIsNone(parse_review(r,TOKEN,NOW))
    def test_sponsorship(self):
        r=row();r[3]+="\nVisa sponsorship is not available."
        self.assertIsNone(parse_review(r,TOKEN,NOW))
    def test_priority(self):
        q={"/job/a_R-456":{},"/job/b_R-123":{}}
        self.assertEqual(prioritize(q,{"R-123"})[0][0],"/job/b_R-123")
if __name__=="__main__": unittest.main()
