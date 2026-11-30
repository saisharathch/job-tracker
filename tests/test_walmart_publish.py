import unittest
from tracker.walmart_publish import plan,PENDING
TOKEN="https://walmart.wd504.myworkdayjobs.com/WalmartExternal"
NOW="2026-11-30 14:00"
def url(n): return "https://careers.walmart.com/us/en/jobs/R-"+str(n)
def data(n,title="Senior Software Engineer",text="Minimum qualifications: 5 years of software engineering experience."):
    return ["1","",[{"url":url(n),"title":title,"content":text}]]
def existing(n,status=PENDING):
    return {"job_key":"workday:"+TOKEN+":R-"+str(n),"status":status,"tracking_status":"Applied","notes":"keep","first_seen":"2026-11-29 00:00"}
class PublicationTests(unittest.TestCase):
    def test_pending_rows(self):
        u,a=plan([], {url(1):data(1)},TOKEN,NOW)
        self.assertEqual(len(a),1)
        self.assertEqual(a[0]["status"],PENDING)
        self.assertEqual(a[0]["location"],"US location unconfirmed")
        self.assertEqual(a[0]["job_url"],url(1))
    def test_preserve_history(self):
        u,a=plan([(2,existing(1))],{url(1):data(1)},TOKEN,NOW)
        self.assertFalse(a)
        self.assertEqual(u[0][1]["notes"],"keep")
        self.assertEqual(u[0][1]["tracking_status"],"Applied")
    def test_no_downgrade(self):
        u,a=plan([(2,existing(1,"Active")),(3,existing(2,"Closed"))],{url(1):data(1),url(2):data(2)},TOKEN,NOW)
        self.assertEqual((u,a),([],[]))
    def test_filters(self):
        for d in (data(1,"Staff Software Engineer"),data(1,"Data Engineer"),data(1,text="10 years of software engineering experience."),data(1,text="Visa sponsorship is not available."),data(1,text="Primary Location: Bengaluru, India")):
            self.assertEqual(plan([],{url(1):d},TOKEN,NOW),([],[]))
    def test_applied_duplicate(self):
        self.assertEqual(plan([],{url(1):data(1)},TOKEN,NOW,{"R-1"}),([],[]))
    def test_later_exclusion(self):
        u,a=plan([(2,existing(1))],{url(1):data(1,text="Visa sponsorship is not available.")},TOKEN,NOW)
        self.assertEqual(u[0][1]["status"],"Excluded")
        self.assertFalse(a)
if __name__=="__main__": unittest.main()
