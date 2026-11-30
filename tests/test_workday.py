import unittest
from tracker.workday import parse_board, token_for, fetch, PILOT

class WorkdayTests(unittest.TestCase):
    def test_board(self):
        self.assertEqual(parse_board(PILOT["Target"]), ("target.wd5.myworkdayjobs.com","target","targetcareers"))
        self.assertEqual(token_for(PILOT["Target"]), token_for(token_for(PILOT["Target"])))
        with self.assertRaises(ValueError):
            parse_board("https://target.wd5.myworkdayjobs.com.evil.example/site")
    def test_search_dedupe_and_detail(self):
        calls = []
        def request(method,url,**kwargs):
            calls.append((method,url))
            if method=="POST":
                return {"total":1,"jobPostings":[{"externalPath":"/job/US/Engineer_R1","title":"Software Engineer","locationsText":"Minneapolis, MN"}]}
            return {"jobPostingInfo":{"jobReqId":"R1","title":"Software Engineer","jobDescription":"<p>Java and React</p>","location":"Minneapolis, MN","startDate":"2026-01-02","jobRequisitionLocation":{"country":{"alpha2Code":"US"}}}}
        jobs=fetch(token_for(PILOT["Target"]),"Target",request)
        self.assertEqual(len(jobs),1)
        self.assertEqual(jobs[0].id,"R1")
        self.assertEqual(jobs[0].description,"Java and React")
        self.assertIn("United States",jobs[0].location)
        self.assertEqual(sum(m=="GET" for m,u in calls),1)
    def test_incomplete_pagination(self):
        def request(method,url,**kwargs):
            return {"total":1,"jobPostings":[]}
        with self.assertRaises(ValueError):
            fetch(token_for(PILOT["Target"]),"Target",request)

if __name__=="__main__":
    unittest.main()
