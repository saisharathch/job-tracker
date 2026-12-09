"""Phase 11: incremental publication and complete snapshot generation."""
import unittest
from unittest.mock import MagicMock, patch
from gspread.utils import rowcol_to_a1
from database import migrate
from tracker import sheet


def row(**values):
    return {**dict.fromkeys(sheet.COMPANY_JOB_HEADERS,""), **values}


class PublicationTests(unittest.TestCase):
    def test_only_changed_scraper_cells_and_contiguous_rows(self):
        old=row(job_key="a", title="Engineer", last_seen="old", match_score="10",
                tracking_status="Applied", notes="private")
        new={**old,"last_seen":"new","match_score":10,"tracking_status":"New","notes":""}
        col=sheet.COMPANY_JOB_HEADERS.index("last_seen")+1
        expected=[{"range":f"{rowcol_to_a1(2,col)}:{rowcol_to_a1(3,col)}",
                   "values":[["new"],["new"]]}]
        self.assertEqual(sheet.plan_cell_updates([(2,new),(3,new)],[(2,old),(3,old)],sheet.COMPANY_JOB_HEADERS),expected)

    def test_contiguous_columns_and_removal_are_written(self):
        old=row(title="Old",role_type="Backend",notes="keep")
        new={**old,"title":"New","role_type":"","notes":"erase?"}
        first=sheet.COMPANY_JOB_HEADERS.index("title")+1
        expected=[{"range":f"{rowcol_to_a1(2,first)}:{rowcol_to_a1(2,first+1)}",
                   "values":[["New",""]]}]
        self.assertEqual(sheet.plan_cell_updates([(2,new)],[(2,old)],sheet.COMPANY_JOB_HEADERS),expected)

    def test_employment_column_appends_without_touching_manual_cells(self):
        ws=MagicMock(col_count=len(sheet.PRE_EMPLOYMENT_HEADERS))
        ws.row_values.return_value=sheet.PRE_EMPLOYMENT_HEADERS
        sheet.append_report_headers(ws,sheet.PRE_EMPLOYMENT_HEADERS,sheet.COMPANY_JOB_HEADERS)
        ws.resize.assert_called_once_with(cols=len(sheet.COMPANY_JOB_HEADERS))
        ws.update.assert_called_once_with([["employment_type"]],"Z1",value_input_option="RAW")
        self.assertEqual(sheet.COMPANY_JOB_HEADERS[:-1],sheet.PRE_EMPLOYMENT_HEADERS)
        old=row(job_key="a",tracking_status="Applied",notes="private")
        new={**old,"employment_type":"full-time","tracking_status":"New","notes":""}
        self.assertEqual(sheet.plan_cell_updates([(2,new)],[(2,old)],sheet.COMPANY_JOB_HEADERS),
                         [{"range":"Z2:Z2","values":[["full-time"]]}])
        ws.reset_mock()
        sheet.apply_changes(ws,[(2,new)],[],sheet.COMPANY_JOB_HEADERS)
        ranges=ws.batch_update.call_args.args[0]
        self.assertEqual([entry["range"] for entry in ranges],["A2:W2","Z2:Z2"])
        self.assertEqual(ranges[-1]["values"],[["full-time"]])

    def test_unchanged_rows_make_no_write(self):
        ws=MagicMock()
        old=row(job_key="a",last_seen="now")
        self.assertEqual(sheet.apply_changes(ws,[(2,old)],[],sheet.COMPANY_JOB_HEADERS,existing=[(2,old)]),0)
        ws.batch_update.assert_not_called()
        ws.append_rows.assert_not_called()

    def test_sort_only_skipped_for_unchanged_sorted_dates(self):
        a=row(posted_date="2026-12-06")
        b=row(posted_date="2026-12-05")
        self.assertFalse(sheet.needs_posting_sort([(2,a),(3,b)],[(2,{**a,"last_seen":"now"})],[]))
        self.assertTrue(sheet.needs_posting_sort([(2,b),(3,a)],[],[]))
        self.assertTrue(sheet.needs_posting_sort([(2,a)],[(2,b)],[]))
        self.assertTrue(sheet.needs_posting_sort([(2,a)],[],[b]))
        self.assertTrue(sheet.needs_posting_sort([(2,row(posted_date="unknown"))],[],[]))

    def test_filter_only_skips_exact_existing_configuration(self):
        sh=MagicMock()
        ws=MagicMock(id=37)
        sheet.filter_unapplied(sh,ws)
        target=sh.batch_update.call_args.args[0]["requests"][0]["setBasicFilter"]["filter"]
        sh.reset_mock()
        sheet.filter_unapplied(sh,ws,{"basicFilter":target})
        sh.batch_update.assert_not_called()
        sheet.filter_unapplied(sh,ws,{"basicFilter":{**target,"filterSpecs":[]}})
        sh.batch_update.assert_called_once()


class SourceBatchTests(unittest.TestCase):
    def test_batch_padding_quoting_and_empty_fallback(self):
        sh=MagicMock()
        first=MagicMock(title="Acme's jobs")
        blank=MagicMock(title="A1")
        blank.get_all_values.return_value=[]
        sh.worksheets.return_value=[first,blank]
        sh.values_batch_get.return_value={"valueRanges":[{"range":"'Acme''s jobs'!A1:B2","values":[["a","b"],["one"]]},{"range":"'A1'!A1:Z100"}]}
        self.assertEqual(list(migrate.source_values(sh)),[("Acme's jobs",[["a","b"],["one",""]]),("A1",[])])
        self.assertEqual(sh.values_batch_get.call_args.args[0],["'Acme''s jobs'","'A1'"])
        first.get_all_values.assert_not_called()
        blank.get_all_values.assert_called_once()

    def test_wrong_sheet_identity_fails_closed(self):
        sh=MagicMock()
        sh.worksheets.return_value=[MagicMock(title="Company")]
        sh.values_batch_get.return_value={"valueRanges":[{"range":"Other!A1:B2","values":[["a","b"]]}]}
        with self.assertRaises(ValueError):
            list(migrate.source_values(sh))

    def test_missing_batch_response_fails_closed(self):
        sh=MagicMock()
        sh.worksheets.return_value=[MagicMock(title="Company")]
        sh.values_batch_get.return_value={"valueRanges":[]}
        with self.assertRaises(ValueError):
            list(migrate.source_values(sh))


class SnapshotReuseTests(unittest.TestCase):
    def test_changed_only_upload_and_reused_generation_stamp(self):
        cur=MagicMock()
        source={"same":(["header"],[["a"]]),"changed":(["header"],[["b"]]),"new":(["header"],[])}
        cur.fetchall.return_value=[("same",migrate.digest(list(source["same"])),1),
                                  ("changed","old-digest",1),("removed","old",1)]
        with patch.object(migrate,"write_snapshots") as write:
            self.assertEqual(migrate.write_incremental_snapshots(cur,source),(2,1))
            write.assert_called_once_with(cur,{"changed":source["changed"],"new":source["new"]})
        self.assertIn("imported_at=now()",cur.execute.call_args.args[0])
        self.assertEqual(cur.execute.call_args.args[1],(["same"],))

    def test_all_unchanged_still_get_new_generation(self):
        cur=MagicMock()
        source={"one":(["h"],[["a"]])}
        cur.fetchall.return_value=[("one",migrate.digest(list(source["one"])),1)]
        with patch.object(migrate,"write_snapshots") as write:
            self.assertEqual(migrate.write_incremental_snapshots(cur,source),(0,1))
            write.assert_not_called()
        self.assertEqual(cur.execute.call_args.args[1],(["one"],))


if __name__=="__main__":
    unittest.main()

