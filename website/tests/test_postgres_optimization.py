"""Phase 10 regressions: SQL round trips and unchanged freshness guarantees."""
import unittest
from unittest.mock import MagicMock, patch

from psycopg import OperationalError, errors
from database import migrate
from website import server


class DatabaseReadTests(unittest.TestCase):
    def setUp(self):
        pool=patch.object(server,"_db_idle",[])
        pool.start()
        self.addCleanup(pool.stop)

    def connection(self):
        conn=MagicMock()
        conn.closed=False
        conn.execute.return_value.fetchone.return_value=("owner@example.com",)
        return conn

    def test_reused_reads_use_one_statement_and_no_commit_or_probe(self):
        conn=self.connection()
        with patch.object(migrate,"connect",return_value=conn) as connect:
            for _ in range(2):
                self.assertEqual(server.db_read("select email",("hash",)),("owner@example.com",))
            connect.assert_called_once()
        self.assertEqual(conn.execute.call_count,2)
        conn.execute.assert_called_with("select email",("hash",))
        conn.commit.assert_not_called()
        conn.rollback.assert_not_called()
        self.assertTrue(conn.autocommit)

    def test_read_reconnects_once_on_connection_failure(self):
        broken=self.connection()
        broken.execute.side_effect=OperationalError("disconnected")
        healthy=self.connection()
        with patch.object(migrate,"connect",side_effect=[broken,healthy]) as connect:
            self.assertEqual(server.db_read("select 1"),("owner@example.com",))
            self.assertEqual(connect.call_count,2)
        broken.close.assert_called_once()
        self.assertEqual(server._db_idle,[healthy])

    def test_query_error_does_not_retry(self):
        conn=self.connection()
        conn.execute.side_effect=errors.UndefinedTable("missing")
        with patch.object(migrate,"connect",return_value=conn) as connect:
            with self.assertRaises(errors.UndefinedTable):
                server.db_read("select 1")
            connect.assert_called_once()
        conn.close.assert_called_once()
        self.assertEqual(server._db_idle,[])

    def test_writes_remain_transactional_after_read(self):
        conn=self.connection()
        with patch.object(migrate,"connect",return_value=conn):
            server.db_read("select 1")
            with server.db_connect() as active:
                self.assertFalse(active.autocommit)
                active.execute("update test")
        conn.commit.assert_called_once()
        conn.rollback.assert_called_once()

    def test_write_failure_is_not_replayed(self):
        conn=self.connection()
        with patch.object(migrate,"connect",return_value=conn) as connect:
            with self.assertRaises(RuntimeError):
                with server.db_connect() as active:
                    active.execute("update test")
                    raise RuntimeError("failed")
            connect.assert_called_once()
        conn.commit.assert_not_called()
        conn.close.assert_called_once()


class SnapshotBatchTests(unittest.TestCase):
    def setUp(self):
        self.snapshots={str(i):(["job_key"],[[str(i)]]) for i in range(19)}
        self.cur=MagicMock()

    def records(self, names):
        return [(name,h,r,len(r),migrate.digest([h,r]))
                for name in reversed(names) for h,r in [self.snapshots[name]]]

    def test_validation_batches_and_preserves_full_digest_check(self):
        names=list(self.snapshots)
        self.cur.fetchall.side_effect=[self.records(names[i:i+migrate.VALIDATION_BATCH])
                                       for i in range(0,len(names),migrate.VALIDATION_BATCH)]
        migrate.validate_snapshots(self.cur,self.snapshots)
        self.assertEqual(self.cur.execute.call_count,3)
        self.assertEqual(self.cur.execute.call_args_list[0].args[1],(names[:8],))

    def test_missing_or_corrupt_snapshot_rejected(self):
        source={"0":self.snapshots["0"]}
        good=self.records(["0"])[0]
        for rows in ([],[good,good],[("0",good[1],[["changed"]],good[3],good[4])],
                     [("0",good[1],good[2],2,good[4])]):
            with self.subTest(rows=rows):
                self.cur.fetchall.return_value=rows
                with self.assertRaises(ValueError):
                    migrate.validate_snapshots(self.cur,source)

    def test_batched_upserts_keep_unchanged_rows(self):
        migrate.upsert_jobs(self.cur,[("Example","a",{"job_key":"a"})])
        sql,records=self.cur.executemany.call_args.args
        self.assertIn("where jobs.payload<>excluded.payload",sql)
        self.assertEqual([(company,key) for company,key,_ in records],[("Example","a")])
        migrate.upsert_applications(self.cur,[("a",{"job_key":"a"})])
        sql,records=self.cur.executemany.call_args.args
        self.assertIn("where applications.payload<>excluded.payload",sql)
        self.assertEqual([key for key,_ in records],["a"])

    def test_snapshot_upsert_stamps_every_generation(self):
        migrate.write_snapshots(self.cur,self.snapshots)
        sql,records=self.cur.executemany.call_args.args
        self.assertIn("imported_at=now()",sql)
        self.assertEqual([record[0] for record in records],list(self.snapshots))


if __name__=="__main__":
    unittest.main()
