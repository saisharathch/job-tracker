import unittest
from website.server import job_page

class JobPaginationTests(unittest.TestCase):
    def setUp(self):
        self.data={"rows":[{"company":"A","location":"US","title":"Engineer"},
                           {"company":"B","location":"US","title":"Designer"},
                           {"company":"A","location":"CA","title":"Senior Engineer"}],
                   "source":"postgresql"}
    def test_legacy_response(self):
        self.assertIs(job_page(self.data,None,0,"","",""),self.data)
    def test_filter_before_pagination(self):
        page=job_page(self.data,1,1,"ENGINEER","A","")
        self.assertEqual(page["total"],2)
        self.assertEqual(page["rows"][0]["location"],"CA")
        self.assertEqual(len(self.data["rows"]),3)
    def test_empty_page(self):
        self.assertEqual(job_page(self.data,20,0,"missing","","")["rows"],[])
