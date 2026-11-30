import unittest
from tracker.walmart_incremental import initial, collect, Deferred
from tracker.workday import PILOT, token_for

TOKEN=token_for(PILOT["Walmart"])
def entry(i):
    return {"externalPath":f"/job/US/Engineer_R{i}","title":"Software Engineer","locationsText":"Bentonville, AR"}
def detail(i):
    return {"jobPostingInfo":{"jobReqId":str(i),"title":"Software Engineer","jobDescription":"Java and React","location":"Bentonville, AR","jobRequisitionLocation":{"country":{"alpha2Code":"US"}}}}

class IncrementalTests(unittest.TestCase):
    def test_resume_pages_and_queue(self):
        state=initial()
        def get(method,url,**kw):
            if method=="POST":
                offset=kw["json"]["offset"]
                return {"total":40,"jobPostings":[entry(i) for i in range(offset,offset+20)]}
            return detail(int(url.rsplit("R",1)[1]))
        jobs,stats=collect(TOKEN,state,get,now=100,page_budget=1,detail_budget=2)
        self.assertEqual(len(jobs),2)
        self.assertEqual(state["offset"],20)
        self.assertEqual(len(state["queue"]),18)
        jobs,stats=collect(TOKEN,state,get,now=200,page_budget=1,detail_budget=2)
        self.assertEqual(state["query"],0)
        self.assertEqual(state["offset"],20)
        self.assertEqual(stats["pages"],0)
        self.assertEqual(len(state["queue"]),16)
        self.assertEqual({j.id for j in jobs},{"2","3"})
        jobs,stats=collect(TOKEN,state,get,now=300,page_budget=1,detail_budget=20)
        self.assertEqual(len(jobs),16)
        self.assertEqual(len(state["queue"]),0)
        self.assertEqual(state["offset"],20)
        jobs,stats=collect(TOKEN,state,get,now=400,page_budget=1,detail_budget=2)
        self.assertEqual(stats["pages"],1)
        self.assertEqual(state["query"],1)
        self.assertEqual(state["offset"],0)
        self.assertEqual({j.id for j in jobs},{"20","21"})
    def test_cache_reuse(self):
        state=initial()
        calls=[]
        def get(method,url,**kw):
            calls.append(method)
            return {"total":1,"jobPostings":[entry(1)]} if method=="POST" else detail(1)
        collect(TOKEN,state,get,now=100,page_budget=1)
        jobs,stats=collect(TOKEN,state,get,now=200,page_budget=1)
        self.assertEqual(calls.count("GET"),1)
        self.assertEqual(stats["cached"],1)
        self.assertEqual(len(jobs),1)
    def test_rate_limit_keeps_queue_and_progress(self):
        state=initial()
        def get(method,url,**kw):
            if method=="POST": return {"total":1,"jobPostings":[entry(1)]}
            raise Deferred(3600)
        jobs,stats=collect(TOKEN,state,get,now=100,page_budget=1)
        self.assertEqual(state["query"],1)
        self.assertEqual(len(state["queue"]),1)
        self.assertEqual(state["cooldown"],3700)
        self.assertEqual(stats["deferred"],1)
        def forbidden(*a,**k): self.fail("request during cooldown")
        collect(TOKEN,state,forbidden,now=200)
    def test_incomplete_page_does_not_advance(self):
        state=initial()
        collect(TOKEN,state,lambda *a,**k:{"total":20,"jobPostings":[]},now=100,page_budget=1)
        self.assertEqual(state["offset"],0)
        self.assertEqual(state["query"],0)

if __name__=="__main__":
    unittest.main()
