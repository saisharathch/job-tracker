import unittest
from datetime import date
from tracker.posting_dates import exact,indexed,preserve,workday_date
TODAY=date(2026,11,30)
class PostingDateTests(unittest.TestCase):
    def test_formats(self):
        for value in ("2026-11-25","November 25, 2026","11/25/2026","25 Nov 2026","2026-11-25T12:00:00Z"):
            self.assertEqual(exact(value,TODAY),"2026-11-25")
    def test_unknown_and_future(self):
        for value in ("","Posted 2 days ago","2026-12-01","2026-11-31"):
            self.assertEqual(exact(value,TODAY),"")
    def test_index(self):
        self.assertEqual(indexed([{"content":"Date posted: November 25, 2026","published_date":"2026-11-30"}],TODAY),"2026-11-25")
        self.assertEqual(indexed([{"content":"Updated November 25, 2026; Posted 2 days ago","published_date":"2026-11-30"}],TODAY),"")
    def test_preserve(self):
        self.assertEqual(preserve("2024-06-14","2026-11-29",TODAY),"2024-06-14")
        self.assertEqual(preserve("2026-11-25","",TODAY),"2026-11-25")
    def test_workday(self):
        self.assertEqual(workday_date({"datePosted":"2026-11-25","startDate":"2026-11-29"},today=TODAY),"2026-11-25")
        self.assertEqual(workday_date({},{"postedOn":"Posted 30+ Days Ago"},TODAY),"")
if __name__=="__main__": unittest.main()
