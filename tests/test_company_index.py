import unittest
from tracker.company_index import canonical,identity,ingest,plan
URL="https://corporate.target.com/jobs/w15/12/sr-engineer-developer-platform"
def item(title="Sr Engineer",text="Job Id: R0001234567\nBrooklyn Park, MN\n5 years of software development experience.",url=URL):
    return {"url":url,"title":title,"content":text}
class TargetTests(unittest.TestCase):
    def test_official(self):
        self.assertFalse(canonical(URL.replace("corporate.target.com","corporate.target.com.bad.com")))
        self.assertEqual(identity(item())[0],"R0001234567")
    def test_publication(self):
        cache={}; ingest(cache,[item()],1)
        updates,rows=plan([],cache,"2026-11-30 12:00")
        self.assertEqual(len(rows),1)
        self.assertEqual(rows[0]["status"],"Pending verification")
        self.assertEqual(rows[0]["company"],"Target")
        self.assertEqual(rows[0]["location"],"Brooklyn Park, MN")
    def test_filters(self):
        for x in (item("Staff Engineer"),item("Data Engineer"),item(text=item()["content"]+"\n10 years of software engineering experience."),item(text=item()["content"]+"\nVisa sponsorship is not available."),item(text="Job Id: R0001234567\nBengaluru, India\nSoftware development.")):
            c={}; ingest(c,[x],1); self.assertEqual(plan([],c,"now"),([],[]))
    def test_alias(self):
        c={}; ingest(c,[item(text="Brooklyn Park, MN software development")],1)
        ingest(c,[item()],2)
        self.assertEqual(list(c),["R0001234567"])
    def test_history(self):
        c={}; ingest(c,[item()],1)
        _,rows=plan([],c,"now")
        old=dict(rows[0],tracking_status="Applied",notes="keep")
        u,a=plan([(2,old)],c,"later")
        self.assertFalse(a); self.assertEqual(u[0][1]["notes"],"keep")
        self.assertEqual(u[0][1]["tracking_status"],"Applied")
        self.assertEqual(plan([(2,dict(old,status="Active"))],c,"later"),([],[]))
    def test_unknown_id(self):
        c={}; ingest(c,[item(text="Brooklyn Park, MN software development")],1)
        self.assertEqual(plan([],c,"now"),([],[]))
if __name__=="__main__": unittest.main()
