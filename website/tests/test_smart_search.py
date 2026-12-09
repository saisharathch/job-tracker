"""Phase 15 search, recommendation and pagination regression tests."""
import os
import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import patch
from fastapi.testclient import TestClient
from website import server


class AdvancedSearchTests(unittest.TestCase):
    def setUp(self):
        today=datetime.now(timezone.utc).date()
        self.today=today
        def row(key,fit,age,**extra):
            return {"job_key":key,"title":"Software Engineer","company":"Example",
                    "location":"Austin, TX","tracking_status":"New","status":"Active",
                    "posted_date":(today-timedelta(days=age)).isoformat(),"match_score":"12",
                    "resume_skill_match_pct":fit,"role_type":"Backend","tech_stack":"Python, JavaScript",
                    "sponsorship":"Not specified",**extra}
        self.rows=[row("a","90",1,remote="Yes",sponsorship="Available (stated)"),
                   row("b","85",0,role_type="Frontend",tech_stack="React, JavaScript"),
                   row("c","",4,remote="Yes"),row("d","0",6),
                   row("e","NaN",2),row("f","100",12,remote="Yes")]
        self.index=server.JobPageIndex({"rows":self.rows})

    def page(self,**kw):
        params={"limit":20,"offset":0,"q":"","company":"","location":"","status":"","sort":"default"}
        params.update(kw)
        return self.index.page(**params)

    def ids(self,**kw):
        return [r["job_key"] for r in self.page(**kw)["rows"]]

    def test_salary_and_employment_evidence(self):
        self.rows[0]["salary"]="$120,000–$150,000"
        self.rows[0]["title"]="Software Engineer (Full-time)"
        self.rows[1]["salary"]="Not specified"
        self.rows[1]["title"]="Software Engineer (Contract)"
        self.index=server.JobPageIndex({"rows":self.rows})
        self.assertEqual(self.ids(salary_only=True),["a"])
        self.assertEqual(self.ids(employment="contract"),["b"])
        self.assertEqual(self.ids(employment="full-time",salary_only=True),["a"])
        self.assertEqual(self.ids(employment="unknown"),["c","d","e","f"])

    def test_collected_employment_counts_and_combined_filter(self):
        self.rows[0]["employment_type"]="full-time"
        self.rows[0]["salary"]="$150k/year"
        self.rows[1]["employment_type"]="part-time"
        self.index=server.JobPageIndex({"rows":self.rows})
        result=self.page(employment="full-time",salary_min=100000,salary_period="annual")
        self.assertEqual([r["job_key"] for r in result["rows"]],["a"])
        self.assertEqual(result["facets"]["employment_counts"],
                         {"full-time":1,"part-time":1,"contract":0,"internship":0,"unknown":4})

    def test_salary_range_filter_before_pagination_and_period_counts(self):
        for row, salary in zip(self.rows, ("$120k-$150k/year", "$150k-$180k/year",
                                          "$65/hour", "$150k", "CAD $150k/year", "")):
            row["salary"]=salary
        self.index=server.JobPageIndex({"rows":self.rows})
        result=self.page(limit=1,salary_period="annual",salary_min=150000,salary_max=170000)
        self.assertEqual(result["total"],2)
        self.assertEqual([r["job_key"] for r in result["rows"]],["a"])
        self.assertEqual(self.ids(limit=1,offset=1,salary_period="annual",salary_min=150000,salary_max=170000),["b"])
        self.assertEqual(self.ids(salary_period="annual",salary_min=150001),["b"])
        self.assertEqual(self.ids(salary_period="hourly",salary_min=60),["c"])
        self.assertEqual(self.ids(salary_period="unspecified",salary_min=140000),["d"])
        self.assertEqual(result["facets"]["salary_periods"],{"annual":2,"hourly":1,"unspecified":1})
        self.assertEqual(self.ids(salary_period="annual",salary_max=100000),[])

    def test_multi_word_search_and_normalized_cache(self):
        self.assertEqual(self.ids(q="engineer python"),["a","c","d","e","f"])
        self.assertEqual(self.ids(q="PYTHON  Engineer"),["a","c","d","e","f"])
        self.assertEqual(len(self.index.queries),1)

    def test_combined_filters_before_pagination(self):
        params=dict(role="Backend",skill="JS",remote_only=True,max_age_days=7,min_match=80,
                    sponsorship="Available (stated)",sort="recommended")
        result=self.page(limit=1,**params)
        self.assertEqual(result["total"],1)
        self.assertEqual(self.ids(**params),["a"])
        self.assertEqual(self.ids(offset=1,**params),[])
        self.assertEqual(result["facets"]["roles"],["Backend","Frontend"])
        self.assertIn("javascript",result["facets"]["skills"])
        self.assertEqual(result["record_count"],6)

    def test_recommendations_ignore_keyword_score_and_unknown_last(self):
        self.assertEqual(self.ids(sort="recommended"),["f","a","b","d","e","c"])
        self.assertEqual(self.ids(min_match=80,sort="recommended"),["f","a","b"])
        self.assertEqual(self.ids(max_age_days=1),["b"])

    def test_filter_keys_isolate_cache_and_bound_queries(self):
        self.assertEqual(self.ids(role="Frontend"),["b"])
        self.assertEqual(self.ids(role="Backend",skill="React"),[])
        for threshold in range(1,21):
            self.page(min_match=threshold)
        self.assertEqual(len(self.index.queries),self.index.QUERY_LIMIT)

    def test_authenticated_api_pagination_and_parameter_validation(self):
        self.rows[0]["salary"]="$120k-$150k/year"
        self.rows[1]["salary"]="$80/hour"
        raw=[("Example",i+2,r) for i,r in enumerate(self.rows)]
        with patch.object(server,"_cache",{}), patch.dict(os.environ,{"GOOGLE_CLIENT_ID":"test","ALLOWED_EMAILS":"owner@example.com"}), patch.object(server.id_token,"verify_oauth2_token",return_value={"email":"owner@example.com","email_verified":True}), patch.object(server,"mirror_company_rows",return_value=raw) as source:
            with TestClient(server.app) as client:
                url="/api/jobs?sort=recommended&min_match=80"
                self.assertEqual(client.get(url).status_code,401)
                headers={"Authorization":"Bearer test"}
                response=client.get(url,headers=headers)
                self.assertEqual(response.status_code,200)
                self.assertEqual(response.json()["limit"],20)
                self.assertEqual([r["job_key"] for r in response.json()["rows"]],["f","a","b"])
                self.assertEqual(response.headers["cache-control"],"private, no-store")
                self.assertEqual(client.get(url+"&offset=1&limit=1",headers=headers).headers["x-tracker-cache"],"hit")
                annual=client.get("/api/jobs?salary_period=annual&salary_min=125000&salary_max=145000",headers=headers)
                self.assertEqual(annual.status_code,200)
                self.assertEqual([r["job_key"] for r in annual.json()["rows"]],["a"])
                self.assertEqual(annual.json()["total"],1)
                self.assertEqual(source.call_count,1)
                for bad in ("min_match=101","max_age_days=-1","sort=bad","salary_min=100000","salary_period=annual","salary_period=monthly&salary_min=1","salary_period=annual&salary_min=0","salary_period=annual&salary_min=2&salary_max=1","salary_period=hourly&salary_min=10000001"):
                    self.assertEqual(client.get("/api/jobs?"+bad,headers=headers).status_code,422)


if __name__=="__main__":
    unittest.main()

