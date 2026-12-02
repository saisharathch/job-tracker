import unittest
from tracker.walmart_scheduled import select_enrichment, merge, TTL
from tracker.tavily_budget import Budget, MONTH_CAP, paced_cap
from unittest.mock import patch
from datetime import datetime, timezone

def url(n): return "https://careers.walmart.com/us/en/jobs/R-"+str(n)
def item(n,title="Software Engineer"): return {"url":url(n),"title":title,"content":"Primary Location: Bentonville, AR"}

class ScheduledTests(unittest.TestCase):
    def test_rotation(self):
        now=TTL*2
        cache={url(1):[str(now),"",[item(1)]],url(2):[str(now),str(now),[item(2)]],
               url(3):[str(now),"",[item(3)]],url(4):[str(now),"",[item(4,"Staff Software Engineer")]],
               url(5):[str(now),str(now-TTL),[item(5)]]}
        self.assertEqual(select_enrichment(cache,now,{"R-3"}),[url(1),url(5)])
    def test_cache(self):
        self.assertEqual(len(merge([item(1)],[item(1)])),1)
        self.assertLessEqual(len(merge([], [dict(item(1),content=str(i)*3000) for i in range(10)])),6)
    def test_budget_persistent(self):
        class WS:
            rows=[["month_utc","reserved_requests"],["2026-11",MONTH_CAP-1]]
            def get_all_values(self): return self.rows
            def update(self,values,range_name,**kwargs): self.rows[1][1]=values[0][0]
        ws=WS()
        with patch("tracker.sheet._get_or_create",return_value=ws):
            now=datetime(2026,11,30,tzinfo=timezone.utc)
            self.assertTrue(Budget(None,now).reserve())
            self.assertFalse(Budget(None,now).reserve())
            self.assertEqual(ws.rows[1][1], MONTH_CAP)

    def test_budget_daily_pacing(self):
        class WS:
            rows=[["month_utc","reserved_requests"],["2026-11",19]]
            def get_all_values(self): return self.rows
            def update(self,values,range_name,**kwargs): self.rows[1][1]=values[0][0]
        ws=WS()
        with patch("tracker.sheet._get_or_create",return_value=ws):
            day1=datetime(2026,11,1,tzinfo=timezone.utc)
            day2=datetime(2026,11,2,tzinfo=timezone.utc)
            self.assertTrue(Budget(None,day1).reserve())
            self.assertFalse(Budget(None,day1).reserve())
            self.assertEqual(ws.rows[1][1],20)
            self.assertTrue(Budget(None,day2).reserve())
            self.assertEqual(ws.rows[1][1],21)
            ws.rows[1][1]=599
            self.assertFalse(Budget(None,day2).reserve())
            self.assertEqual(ws.rows[1][1],599)

    def test_pacing_calendar_lengths(self):
        for month,day in [(1,31),(2,28),(4,30)]:
            self.assertEqual(paced_cap(datetime(2026,month,day,tzinfo=timezone.utc)),MONTH_CAP)
        self.assertEqual(paced_cap(datetime(2028,2,29,tzinfo=timezone.utc)),MONTH_CAP)

if __name__=="__main__": unittest.main()
