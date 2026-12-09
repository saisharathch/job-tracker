"""Run against an isolated PostgreSQL service in CI, never production."""
import os
from pathlib import Path
import unittest

URL=os.getenv("EDGE_TEST_DATABASE_URL")

@unittest.skipUnless(URL,"requires isolated PostgreSQL test service")
class EdgeSQLTests(unittest.TestCase):
    def test_auth_generation_and_least_privilege(self):
        import psycopg
        from psycopg.types.json import Jsonb
        base=Path(__file__).resolve().parents[2]
        with psycopg.connect(URL,autocommit=True) as conn:
            conn.execute("create role anon; create role authenticated")
            conn.execute((base/"database/schema.sql").read_text())
            conn.execute((base/"database/edge_reads.sql").read_text())
            conn.execute((base/"database/edge_reports.sql").read_text())
            h="a"*64
            conn.execute("insert into tracker_private.sessions(token_hash,email,expires_at) values(%s,'owner@example.com',now()+interval '1 hour')",(h,))
            ts=conn.execute("insert into tracker_private.sync_runs(sheet_count,job_count,application_count,payload_bytes) values(1,1,0,10) returning completed_at").fetchone()[0]
            conn.execute("insert into tracker_private.snapshots(sheet_name,headers,rows,row_count,digest,imported_at) values('Top Matches','[]','[]',0,'digest',%s)",(ts,))
            conn.execute("insert into tracker_private.edge_matches values(true,%s,(now() at time zone 'UTC')::date,%s)",(ts,Jsonb({"columns":["title"],"rows":[{"title":"Example"}],"source":"postgresql"})))
            def read(route="matches",key=h,allowed=["owner@example.com"]):
                return conn.execute("select tracker_private.edge_read(%s,%s,%s::text[])",(key,route,allowed)).fetchone()[0]
            headers=["name","name","count"]
            rows=[["first","last","2"],["","",""],["only"],["","","","extra"]]
            for name in ["Job Insights","Application Analytics","Discovery Audit","Unknown Posting Date"]:
                conn.execute("insert into tracker_private.snapshots(sheet_name,headers,rows,row_count,digest,imported_at) values(%s,%s,%s,%s,'digest',%s)",
                             (name,Jsonb(headers),Jsonb(rows),len(rows),ts))
            conn.execute("update tracker_private.sync_runs set sheet_count=5")
            def report(route="insights",key=h,allowed=["owner@example.com"]):
                return conn.execute("select tracker_private.edge_report(%s,%s,%s::text[])",(key,route,allowed)).fetchone()[0]
            conn.execute("set role tracker_edge_reader")
            self.assertEqual(read("session")["data"]["email"],"owner@example.com")
            self.assertEqual(read()["data"]["rows"],[{"title":"Example"}])
            self.assertEqual(read("sync-status")["data"]["mirror_status"],"current")
            self.assertEqual(read(key="b"*64)["status"],401)
            self.assertEqual(read(allowed=["other@example.com"])["status"],403)
            self.assertEqual(read("applications")["status"],401)
            for route in ["insights","analytics","audit","unknown"]:
                result=report(route)
                self.assertEqual(result["status"],200)
                self.assertEqual(result["data"]["rows"],[dict(zip(headers,r)) for r in rows if any(r)])
                self.assertEqual(result["data"]["columns"],headers)
            self.assertEqual(report("applications")["status"],503)
            self.assertEqual(report(key="b"*64)["status"],401)
            self.assertEqual(report(allowed=["other@example.com"])["status"],403)
            self.assertFalse(conn.execute("select has_function_privilege('anon','tracker_private.edge_report(text,text,text[])','EXECUTE')").fetchone()[0])
            self.assertFalse(conn.execute("select has_table_privilege(current_user,'tracker_private.sessions','SELECT')").fetchone()[0])
            self.assertFalse(conn.execute("select has_table_privilege(current_user,'tracker_private.edge_matches','UPDATE')").fetchone()[0])
            self.assertFalse(conn.execute("select has_function_privilege('anon','tracker_private.edge_read(text,text,text[])','EXECUTE')").fetchone()[0])
            conn.execute("reset role")
            conn.execute("update tracker_private.snapshots set rows=%s,row_count=1 where sheet_name='Job Insights'",(Jsonb([["x"*262144]]),))
            self.assertEqual(report()["status"],503)
            conn.execute("update tracker_private.snapshots set rows=%s,row_count=1 where sheet_name='Job Insights'",(Jsonb([[123]]),))
            self.assertEqual(report()["status"],503)
            conn.execute("update tracker_private.edge_matches set utc_day=utc_day-1")
            self.assertEqual(read()["status"],503)
            conn.execute("update tracker_private.edge_matches set utc_day=(now() at time zone 'UTC')::date")
            conn.execute("update tracker_private.snapshots set imported_at='epoch'")
            self.assertEqual(read()["status"],503)
            self.assertEqual(read("sync-status")["data"]["mirror_status"],"invalidated")
            self.assertEqual(report("analytics")["status"],503)
            conn.execute("update tracker_private.sessions set expires_at=now()-interval '1 second'")
            self.assertEqual(read("session")["status"],401)
