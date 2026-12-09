import os
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from website import server
from tracker.application_management import HEADERS

class WebsiteTests(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(server.app)
        server._cache.clear()
        mirror=patch.object(server,"_mirror_disabled_until",0.0)
        mirror.start()
        self.addCleanup(mirror.stop)
        self.addCleanup(server._cache.clear)
        env=patch.dict(os.environ,{"GOOGLE_CLIENT_ID":"test-client","ALLOWED_EMAILS":"owner@example.com","DATABASE_URL":""})
        env.start()
        self.addCleanup(env.stop)
        claims=patch.object(server.id_token,"verify_oauth2_token",return_value={"email":"owner@example.com","email_verified":True})
        self.verify=claims.start()
        self.addCleanup(claims.stop)
        self.headers={"Authorization":"Bearer test-token"}

    def test_private_routes(self):
        self.assertEqual(self.client.get("/api/views/matches").status_code,401)
        self.assertEqual(self.client.patch("/api/applications",json={"job_key":"a","fields":{"application_notes":"test"}}).status_code,401)
        self.verify.return_value={"email":"other@example.com","email_verified":True}
        self.assertEqual(self.client.get("/api/views/matches",headers=self.headers).status_code,403)
        self.verify.return_value={"email":"owner@example.com","email_verified":False}
        self.assertEqual(self.client.get("/api/views/matches",headers=self.headers).status_code,403)

    def test_configuration_fails_closed(self):
        with patch.dict(os.environ,{"ALLOWED_EMAILS":""}):
            self.assertEqual(self.client.get("/api/views/matches",headers=self.headers).status_code,503)

    def test_invalid_token(self):
        self.verify.side_effect=ValueError("invalid")
        self.assertEqual(self.client.get("/api/views/matches",headers=self.headers).status_code,401)

    def test_view_cache(self):
        with patch.object(server.sheet,"connect") as connect:
            connect.return_value.worksheet.return_value.get_all_values.return_value=[["job_key","application_notes"],["a","private"]]
            for _ in range(2):
                response=self.client.get("/api/views/followups",headers=self.headers)
                self.assertEqual(response.status_code,200)
                self.assertEqual(response.json()["rows"][0]["job_key"],"a")
                self.assertEqual(response.headers["cache-control"],"private, no-store")
            connect.assert_called_once()

    def test_company_directory_private_cached_and_authoritative_reload(self):
        from tracker.company_directory import HEADERS
        self.assertEqual(self.client.get("/api/views/companies").status_code,401)
        values=[HEADERS,["Acme","https://example.com/careers","Monitoring","greenhouse","Search completed","2","1","0","","","direct","2026-12-09T18:00:00+00:00"]]
        with patch.object(server,"snapshot_values",return_value=values) as mirror, patch.object(server.sheet,"connect") as connect:
            connect.return_value.worksheet.return_value.get_all_values.return_value=values
            first=self.client.get("/api/views/companies",headers=self.headers)
            self.assertEqual(first.status_code,200)
            self.assertEqual(first.json()["rows"][0]["monitoring"],"Monitoring")
            self.assertEqual(first.headers["cache-control"],"private, no-store")
            self.assertEqual(self.client.get("/api/views/companies",headers=self.headers).headers["X-Tracker-Cache"],"hit")
            refreshed=self.client.get("/api/views/companies?refresh=true",headers=self.headers)
            self.assertEqual(refreshed.json()["source"],"sheets")
            connect.assert_called_once()
            mirror.assert_called_once_with("Company Directory")

    def test_applications_are_uncached_and_normalized(self):
        with patch.object(server.sheet,"connect") as connect:
            ws=connect.return_value.worksheet.return_value
            row=["a","Test","Engineer","https://example.com/job"," applied "]
            ws.get_all_values.return_value=[HEADERS,row]
            first=self.client.get("/api/views/applications",headers=self.headers)
            self.assertEqual(first.status_code,200)
            self.assertEqual(first.json()["rows"][0]["tracking_status"],"Applied")
            ws.get_all_values.return_value=[HEADERS,[*row[:4],"Interview"]]
            second=self.client.get("/api/views/applications",headers=self.headers)
            self.assertEqual(second.status_code,200)
            self.assertEqual(second.json()["rows"][0]["tracking_status"],"Interview")
            self.assertEqual(connect.call_count,2)

    def test_reject_unsafe_edits(self):
        with patch.object(server.sheet,"connect") as connect:
            for fields in [{"tracking_status":"Applied"},{"application_date":"2026-02-30"},{"interview_stage":"Unknown stage"},{}]:
                response=self.client.patch("/api/applications",headers=self.headers,json={"job_key":"a","fields":fields})
                self.assertEqual(response.status_code,422)
            connect.assert_not_called()

    def test_write_manual_cell_only(self):
        with patch.object(server.sheet,"connect") as connect:
            ws=connect.return_value.worksheet.return_value
            ws.get_all_values.return_value=[HEADERS,["a"]]
            response=self.client.patch("/api/applications",headers=self.headers,json={"job_key":"a","fields":{"application_notes":"=literal"}})
            self.assertEqual(response.status_code,200)
            ws.batch_update.assert_called_once_with([{"range":"L2","values":[["=literal"]]}],value_input_option="RAW")

    def test_stale_application_patch_rejected(self):
        with patch.object(server.sheet,"connect") as connect:
            ws=connect.return_value.worksheet.return_value
            row=["a"]+[""]*10+["updated elsewhere"]
            ws.get_all_values.return_value=[HEADERS,row]
            response=self.client.patch("/api/applications",headers=self.headers,json={
                "job_key":"a","fields":{"application_notes":"my change"},
                "expected_fields":{"application_notes":"old notes"}})
            self.assertEqual(response.status_code,409)
            ws.batch_update.assert_not_called()

    def test_expected_fields_only_check_changed_columns(self):
        with patch.object(server.sheet,"connect") as connect:
            ws=connect.return_value.worksheet.return_value
            row=["a"]+[""]*10+["updated elsewhere"]
            ws.get_all_values.return_value=[HEADERS,row]
            response=self.client.patch("/api/applications",headers=self.headers,json={
                "job_key":"a","fields":{"follow_up_date":"2026-12-07"},
                "expected_fields":{"follow_up_date":""}})
            self.assertEqual(response.status_code,200)
            ws.batch_update.assert_called_once_with([{"range":"K2","values":[["2026-12-07"]]}],value_input_option="RAW")

    def test_expected_fields_must_cover_patch(self):
        with patch.object(server.sheet,"connect") as connect:
            response=self.client.patch("/api/applications",headers=self.headers,json={
                "job_key":"a","fields":{"application_notes":"new"},"expected_fields":{}})
            self.assertEqual(response.status_code,422)
            connect.assert_not_called()

    def test_duplicate_key_blocks_write(self):
        with patch.object(server.sheet,"connect") as connect:
            ws=connect.return_value.worksheet.return_value
            ws.get_all_values.return_value=[HEADERS,["a"],["a"]]
            response=self.client.patch("/api/applications",headers=self.headers,json={"job_key":"a","fields":{"application_notes":"test"}})
            self.assertEqual(response.status_code,409)
            ws.batch_update.assert_not_called()

if __name__=="__main__": unittest.main()

