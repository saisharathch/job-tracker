"""Phase 12: bounded query reuse and authenticated refresh semantics."""
import os
import time
import unittest
from datetime import datetime,timezone,timedelta
from unittest.mock import patch
from fastapi.testclient import TestClient
from website import server


class QueryIndexTests(unittest.TestCase):
    def setUp(self):
        self.result={"rows":[{"company":"A","title":"Engineer","location":"US","match_score":"3"},
                             {"company":"B","title":"Engineer","location":"US","match_score":"8"},
                             {"company":"C","title":"Designer","location":"CA"}]}
        self.index=server.JobPageIndex(self.result)

    def test_pages_share_search_and_sort_work(self):
        a=self.index.page(1,0,"Engineer","","","","score")
        b=self.index.page(1,1,"ENGINEER","","","","score")
        self.assertEqual([a["rows"][0]["company"],b["rows"][0]["company"]],["B","A"])
        self.assertEqual(a["facets"]["companies"],["A","B","C"])
        self.assertEqual(b["total"],2)
        self.assertEqual(len(self.index.queries),1)
        self.assertEqual(len(self.result["rows"]),3)

    def test_query_cache_is_bounded(self):
        for n in range(20):
            self.index.page(1,0,str(n),"","","","default")
        self.assertEqual(len(self.index.queries),self.index.QUERY_LIMIT)

    def test_date_sensitive_entry_expires_at_midnight(self):
        previous=(datetime.now(timezone.utc)-timedelta(days=1)).isoformat()
        with patch.dict(server._cache,{"jobs":(time.monotonic(),{"updated_at":previous},self.index)}):
            self.assertIsNone(server.cached_result("jobs"))


class CacheRouteTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(server.app)
        server._cache.clear()
        self.addCleanup(server._cache.clear)
        env=patch.dict(os.environ,{"GOOGLE_CLIENT_ID":"test","ALLOWED_EMAILS":"owner@example.com","DATABASE_URL":""})
        env.start();self.addCleanup(env.stop)
        auth=patch.object(server.id_token,"verify_oauth2_token",return_value={"email":"owner@example.com","email_verified":True})
        self.verify=auth.start();self.addCleanup(auth.stop)
        self.headers={"Authorization":"Bearer test"}

    def test_explicit_reload_bypasses_report_cache(self):
        with patch.object(server.sheet,"connect") as connect:
            ws=connect.return_value.worksheet.return_value
            ws.get_all_values.return_value=[["company"],["Old"]]
            first=self.client.get("/api/views/audit",headers=self.headers)
            ws.get_all_values.return_value=[["company"],["New"]]
            cached=self.client.get("/api/views/audit",headers=self.headers)
            reload=self.client.get("/api/views/audit?refresh=true",headers=self.headers)
            self.assertEqual(first.headers["x-tracker-cache"],"miss")
            self.assertEqual(cached.headers["x-tracker-cache"],"hit")
            self.assertEqual(cached.json()["rows"][0]["company"],"Old")
            self.assertEqual(reload.headers["x-tracker-cache"],"bypass")
            self.assertEqual(reload.json()["rows"][0]["company"],"New")
            self.assertEqual(reload.headers["cache-control"],"private, no-store")
            self.assertEqual(connect.call_count,2)
            self.verify.return_value={"email":"removed@example.com","email_verified":True}
            self.assertEqual(self.client.get("/api/views/audit",headers=self.headers).status_code,403)

    def test_explicit_report_reload_reads_sheets_even_with_mirror(self):
        with patch.object(server,"snapshot_values",return_value=[["company"],["Mirror"]]) as mirror, patch.object(server.sheet,"connect") as connect:
            connect.return_value.worksheet.return_value.get_all_values.return_value=[["company"],["Authoritative"]]
            first=self.client.get("/api/views/audit",headers=self.headers)
            reload=self.client.get("/api/views/audit?refresh=true",headers=self.headers)
            self.assertEqual(first.json()["rows"][0]["company"],"Mirror")
            self.assertEqual(reload.json()["rows"][0]["company"],"Authoritative")
            self.assertEqual(reload.json()["source"],"sheets")
            mirror.assert_called_once()
            connect.assert_called_once()

    def test_explicit_browse_reload_reads_sheets_even_with_mirror(self):
        today=datetime.now(timezone.utc).date().isoformat()
        row={"job_key":"a","company":"Example","title":"Software Engineer","status":"Active",
             "tracking_status":"New","posted_date":today}
        with patch.object(server,"mirror_company_rows",return_value=[("Example",2,row)]) as mirror, patch.object(server,"company_rows",return_value=[("Example",2,{**row,"title":"Software Engineer II"})]) as source, patch.object(server.sheet,"connect"):
            first=self.client.get("/api/jobs?limit=1",headers=self.headers)
            reload=self.client.get("/api/jobs?limit=1&refresh=true",headers=self.headers)
            self.assertEqual(first.json()["source"],"postgresql")
            self.assertEqual(reload.json()["source"],"sheets")
            self.assertEqual(reload.json()["rows"][0]["title"],"Software Engineer II")
            mirror.assert_called_once()
            source.assert_called_once()

    def test_browse_cache_reuses_index_and_saved_bypasses(self):
        today=datetime.now(timezone.utc).date().isoformat()
        row={"job_key":"a","company":"Example","title":"Software Engineer","status":"Active",
             "tracking_status":"Interested","posted_date":today}
        with patch.object(server,"company_rows",return_value=[("Example",2,row)]) as source, patch.object(server.sheet,"connect"):
            first=self.client.get("/api/jobs?limit=1",headers=self.headers)
            index=server._cache["jobs"][2]
            second=self.client.get("/api/jobs?limit=1&offset=1",headers=self.headers)
            self.assertEqual(first.status_code,200)
            self.assertEqual(second.headers["x-tracker-cache"],"hit")
            self.assertIs(server._cache["jobs"][2],index)
            self.assertEqual(len(index.queries),1)
            for _ in range(2):
                saved=self.client.get("/api/jobs?saved=true",headers=self.headers)
                self.assertEqual(saved.headers["x-tracker-cache"],"bypass")
            self.assertNotIn("saved",server._cache)
            self.assertEqual(source.call_count,3)


if __name__=="__main__":unittest.main()
