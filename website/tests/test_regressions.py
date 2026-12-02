"""Regression coverage for private sessions, mirror reads and job eligibility."""
import os
import unittest
from datetime import date
from unittest.mock import MagicMock, patch
from fastapi.testclient import TestClient
from website import server

ORIGIN="https://private-job-tracker.onrender.com"

class RegressionTests(unittest.TestCase):
    def setUp(self):
        server._cache.clear()
        self.addCleanup(server._cache.clear)
        self.client=TestClient(server.app,base_url=ORIGIN)
        self.env=patch.dict(os.environ,{"GOOGLE_CLIENT_ID":"test-client","ALLOWED_EMAILS":"owner@example.com","WEBSITE_ORIGIN":ORIGIN,"DATABASE_URL":"mock"})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.auth=patch.object(server.id_token,"verify_oauth2_token",return_value={"email":"owner@example.com","email_verified":True})
        self.auth.start()
        self.addCleanup(self.auth.stop)
        self.db=patch.object(server,"db_connect")
        self.mock_db=self.db.start()
        self.addCleanup(self.db.stop)
        self.conn=self.mock_db.return_value.__enter__.return_value

    def test_cookie_session_and_logout(self):
        r=self.client.post("/api/session",headers={"Origin":ORIGIN},json={"credential":"mock-google"})
        self.assertEqual(r.status_code,200)
        cookie=r.headers["set-cookie"].lower()
        for flag in ("httponly","secure","samesite=strict","max-age=604800","path=/"):
            self.assertIn(flag,cookie)
        token=self.client.cookies.get(server.COOKIE)
        self.assertNotIn(token,str(self.conn.execute.call_args))
        self.assertIn(server.token_hash(token),str(self.conn.execute.call_args))
        self.conn.execute.return_value.fetchone.return_value=("owner@example.com",)
        self.assertEqual(self.client.get("/api/session").status_code,200)
        self.assertEqual(self.client.delete("/api/session",headers={"Origin":ORIGIN}).status_code,200)
        self.assertIn("delete from tracker_private.sessions",self.conn.execute.call_args.args[0])
        self.assertEqual(self.client.get("/api/session").status_code,401)

    def test_expired_session(self):
        self.client.cookies.set(server.COOKIE,"expired")
        self.conn.execute.return_value.fetchone.return_value=None
        self.assertEqual(self.client.get("/api/session").status_code,401)

    def test_removed_account(self):
        self.client.cookies.set(server.COOKIE,"old")
        self.conn.execute.return_value.fetchone.return_value=("removed@example.com",)
        self.assertEqual(self.client.get("/api/session").status_code,403)

    def test_csrf(self):
        self.client.cookies.set(server.COOKIE,"session")
        for method,path,body in (("POST","/api/session",{"credential":"mock"}),("PATCH","/api/jobs/status",{"company":"Test","job_key":"a","expected_status":"New","tracking_status":"Applied"}),("DELETE","/api/session",None)):
            r=self.client.request(method,path,headers={"Origin":"https://foreign.example"},json=body)
            self.assertEqual(r.status_code,403)
        self.mock_db.assert_not_called()

    def test_database_outage_fails_closed(self):
        self.client.cookies.set(server.COOKIE,"session")
        self.mock_db.side_effect=RuntimeError("private")
        self.assertEqual(self.client.get("/api/session").status_code,503)

    def test_fresh_report_uses_database(self):
        self.conn.execute.return_value.fetchone.return_value=(["company"],[["Test"]])
        with patch.object(server.sheet,"connect") as sheets:
            r=self.client.get("/api/views/audit",headers={"Authorization":"Bearer test"})
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.json()["source"],"postgresql")
            sheets.assert_not_called()
        self.assertIn("imported_at>",self.conn.execute.call_args.args[0])

    def test_missing_report_falls_back(self):
        self.conn.execute.return_value.fetchone.return_value=None
        with patch.object(server.sheet,"connect") as sheets:
            sheets.return_value.worksheet.return_value.get_all_values.return_value=[["company"],["Test"]]
            r=self.client.get("/api/views/audit",headers={"Authorization":"Bearer test"})
            self.assertEqual(r.status_code,200)
            self.assertEqual(r.json()["source"],"sheets")

    def test_application_status_cannot_reset(self):
        self.assertFalse(server.allowed_transition("Applied","New"))
        self.assertFalse(server.allowed_transition("Interview","Interested"))
        self.assertTrue(server.allowed_transition("New","Applied"))
        self.assertTrue(server.allowed_transition("Applied","Interview"))

    def test_regular_browsing_policy(self):
        base={"company":"Test","title":"Software Engineer","status":"Active","tracking_status":"New","posted_date":"2026-12-02"}
        records=[dict(base,job_key="ok"),dict(base,job_key="old",posted_date="2026-11-02"),dict(base,job_key="unknown",posted_date=""),dict(base,job_key="applied",tracking_status="Applied"),dict(base,job_key="excluded",title="Staff Software Engineer"),dict(base,job_key="sponsor",sponsorship="Not available")]
        result=server.browse_rows([("Test",n,row) for n,row in enumerate(records)],date(2026,12,2))
        self.assertEqual([r["job_key"] for r in result],["ok"])

if __name__=="__main__":
    unittest.main()
