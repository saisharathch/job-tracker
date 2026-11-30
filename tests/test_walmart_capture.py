import unittest
from tracker.walmart_capture import parse_response, candidates, decode

def fixture():
    titles=["Principal, Software Engineer","Staff, Software Engineer","Senior Software Engineer",
            "Senior, Software Engineer","Senior Software Engineer","Principal, Software Engineer",
            "Staff, Software Engineer","Staff, Software Engineer","Staff Software Engineer","Staff, Software Engineer"]
    ids=[2595314,2666672,2480919,2608711,2705357,2641467,2560440,2534479,2709314,2654890]
    rows=[{"job_id":f"R-{i}","jobPostingTitle":t,"country":"US","city":"BENTONVILLE","state":"AR","brand":"Walmart","payFrequency":"Annual","minPay":90000,"maxPay":180000,"jobPostingStartDate":1795564800000} for i,t in zip(ids,titles)]
    return {"data":{"jobSearchAssistant":{"tool_messages":[{"status":"success","artifact":{"jobs":rows,"total_jobs":318,"page_size":10,"job_page_number":1}}]}}}

class CaptureTests(unittest.TestCase):
    def test_page(self):
        rows,meta=parse_response(fixture())
        self.assertEqual(meta,{"total":318,"page_size":10,"page":1,"pages":32})
        found,stats=candidates(rows)
        self.assertEqual(set(found),{"R-2480919","R-2608711","R-2705357"})
        self.assertEqual(stats["seniority"],7)
    def test_dedupe(self):
        rows,pages=decode([fixture(),fixture()])
        found,stats=candidates(rows)
        self.assertEqual(len(found),3)
        self.assertEqual(stats["duplicates"],3)
    def test_empty_page(self):
        doc=fixture()
        doc["data"]["jobSearchAssistant"]["tool_messages"][0]["artifact"]["jobs"]=[]
        with self.assertRaises(ValueError): parse_response(doc)
    def test_country(self):
        rows,_=parse_response(fixture())
        rows[2]["country"]="CA"
        found,stats=candidates(rows)
        self.assertNotIn("R-2480919",found)
        self.assertEqual(stats["non_us"],1)

if __name__=="__main__": unittest.main()
