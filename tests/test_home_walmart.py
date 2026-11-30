import unittest
from datetime import datetime, timezone
from tracker.home import walmart_counts
class HomeCountsTests(unittest.TestCase):
    def test_combined(self):
        header=["status","tracking_status","first_seen"]
        rows=[["Active","New","2026-11-29"]]*8+[["Pending verification","New","2026-11-30"]]*22
        rows += [["Pending verification","Applied","2026-11-30"],["Closed","New","2026-11-30"],["Excluded","New","2026-11-30"]]
        self.assertEqual(walmart_counts([header]+rows,0,datetime(2026,11,30,tzinfo=timezone.utc)),(30,22,22))
    def test_empty(self):
        self.assertEqual(walmart_counts([],0),(0,0,0))
if __name__=="__main__": unittest.main()
