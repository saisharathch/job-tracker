import unittest,json
from datetime import datetime,timezone
from tracker.verify_jobs import assess_page,choose,approved,company_rows,reconcile,verification_url,walmart_not_found,verify_row
from tracker import sheet
from types import SimpleNamespace
from unittest.mock import Mock,patch
NOW=datetime(2026,11,30,tzinfo=timezone.utc)
URL="https://careers.walmart.com/us/en/jobs/R-12345"
ROW={"job_key":"workday:walmart:R-12345","company":"Walmart","job_url":URL,"status":"Pending verification","tracking_status":"New","notes":"keep"}
def page(**kw):
    p={"@type":"JobPosting","identifier":{"value":"R-12345"},"title":"Senior Software Engineer","hiringOrganization":{"name":"Walmart"},"description":"Minimum qualifications: 5 years of software development experience. Java and Spring Boot. "+"Build and maintain scalable backend software services. "*7,"jobLocation":{"address":{"addressLocality":"Bentonville","addressRegion":"AR","addressCountry":"US"}},"datePosted":"2026-11-29"}
    p.update(kw)
    return '<script type="application/ld+json">'+json.dumps(p)+'</script>'
class VerificationTests(unittest.TestCase):
    def test_enrich(self):
        outcome,patch,evidence=assess_page(ROW,page(),NOW)
        self.assertIn("Description verified",outcome)
        self.assertIn("Java",patch["tech_stack"])
        self.assertEqual(patch["posted_date"],"2026-11-29")
        self.assertNotIn("status",patch)
        self.assertNotIn("notes",patch)
    def test_expired(self):
        self.assertEqual(assess_page(ROW,page(validThrough="2026-11-28"),NOW)[1],{"status":"Closed"})
    def test_expiry_requires_matching_employer_and_url(self):
        for changes in ({"hiringOrganization":{}},{"hiringOrganization":{"name":"Walmart competitor"}},
                        {"url":"https://careers.walmart.com/us/en/jobs/R-99999"},
                        {"validThrough":"2026-11-28garbage"}):
            values={"validThrough":"2026-11-28",**changes}
            self.assertNotEqual(assess_page(ROW,page(**values),NOW)[1].get("status"),"Closed")
        self.assertEqual(assess_page(ROW,page(validThrough="2026-11-29T22:00:00Z",
            hiringOrganization={"name":"Walmart Inc."}),NOW)[1],{"status":"Closed"})
    def test_wrong_id(self):
        self.assertFalse(assess_page(ROW,page(identifier={"value":"R-99999"}),NOW)[1])
    def test_no_sponsor(self):
        self.assertEqual(assess_page(ROW,page(description="Visa sponsorship is not available. "+"Build software using Java. "*20),NOW)[1]["status"],"Excluded")
    def test_unknown_page(self):
        self.assertFalse(assess_page(ROW,"access denied",NOW)[1])
    def test_queue(self):
        self.assertTrue(approved("Walmart",URL))
        self.assertFalse(approved("Walmart","https://example.com/jobs/R-12345"))
        self.assertEqual(len(choose([("Walmart",2,ROW)],{},NOW)),1)
        self.assertFalse(choose([("Walmart",2,dict(ROW,tracking_status="Applied"))],{},NOW))

class VerificationPublicationTests(unittest.TestCase):
    def values(self,*rows):
        headers=sheet.COMPANY_JOB_HEADERS
        return [headers]+[[row.get(h,"") for h in headers] for row in rows]

    def test_batched_reads_use_quoted_ranges_and_preserve_row_numbers(self):
        names=["Lowe's"]+[f"Employer {i}" for i in range(6)]
        tabs={name:SimpleNamespace(col_count=26) for name in names}
        sh=Mock()
        def batch(ranges,params):
            return {"valueRanges":[{"range":r.replace("!A:Z","!A1:Z3"),
                    "values":self.values({},dict(ROW,company=r))} for r in ranges]}
        sh.values_batch_get.side_effect=batch
        rows=company_rows(sh,tabs,names+names[:1])
        self.assertEqual(sh.values_batch_get.call_count,2)
        self.assertEqual(sh.values_batch_get.call_args_list[0].args[0][0],"'Lowe''s'!A:Z")
        self.assertEqual([(name,n) for name,n,_ in rows],[(name,3) for name in names])

    def test_bad_response_fails_closed(self):
        sh=Mock()
        tabs={"Walmart":SimpleNamespace(col_count=25)}
        for entries in ([],[{"range":"Other!A1:Y2","values":self.values(ROW)}],
                        [{"range":"Walmart!A1:Y2","values":[["wrong"]]}]):
            sh.values_batch_get.return_value={"valueRanges":entries}
            with self.assertRaises(ValueError):
                company_rows(sh,tabs,["Walmart"])
        self.assertEqual(sh.values_batch_get.call_args.args[0],["'Walmart'!A:Y"])

    def test_duplicate_queue_key_and_changed_url(self):
        self.assertFalse(choose([("Walmart",2,ROW),("Walmart",3,ROW)],{},NOW))
        self.assertFalse(choose([("Other",2,ROW)],{},NOW))
        old=[ROW["job_key"],"Walmart",URL,"","","","2026-12-10T00:00:00+00:00"]
        self.assertFalse(choose([("Walmart",2,ROW)],{ROW["job_key"]:old},NOW))
        old[2]=URL+"-old"
        self.assertEqual(len(choose([("Walmart",2,ROW)],{ROW["job_key"]:old},NOW)),1)

    def test_reconcile_moved_row_and_preserve_manual_changes(self):
        other=dict(ROW,job_key="other")
        current=dict(ROW,notes="updated",tracking_status="Interested")
        existing,updates,skipped=reconcile("Walmart",[(ROW,{"status":"Closed","notes":"wrong"})],self.values(other,current))
        self.assertFalse(skipped)
        self.assertEqual(updates[0][0],3)
        self.assertEqual(updates[0][1]["status"],"Closed")
        self.assertEqual(updates[0][1]["notes"],"updated")
        self.assertEqual(updates[0][1]["tracking_status"],"Interested")
        self.assertEqual(existing[1][1]["status"],ROW["status"])

    def test_changed_or_duplicate_rows_deferred(self):
        for current in ([],[ROW,ROW],[dict(ROW,status="Closed")],
                        [dict(ROW,job_url=URL+"-new")],[dict(ROW,tracking_status="Applied")],
                        [dict(ROW,last_seen="later")]):
            _,updates,skipped=reconcile("Walmart",[(ROW,{"status":"Excluded"})],self.values(*current))
            self.assertFalse(updates)
            self.assertEqual(skipped,{ROW["job_key"]})

    def test_no_op_does_not_write(self):
        _,updates,skipped=reconcile("Walmart",[(ROW,{"status":ROW["status"]})],self.values(ROW))
        self.assertFalse(updates)
        self.assertFalse(skipped)






class WalmartOfficialLinkTests(unittest.TestCase):
    def test_workday_requisition_checked_on_official_site(self):
        workday = "https://walmart.wd504.myworkdayjobs.com/WalmartExternal/job/Bellevue-WA/Software-Engineer-III_R-12345"
        row = dict(ROW, job_url=workday, status="Active")
        self.assertEqual(verification_url(row), URL)
        self.assertEqual(choose([("Walmart",2,row)],{},NOW), [("Walmart",2,row)])
        self.assertEqual(verification_url(dict(row,job_key="workday:walmart:R-99999")), "")
        self.assertEqual(verification_url(dict(row,job_url=workday.replace(".com/",".com.example/"))), "")
        self.assertEqual(verification_url(dict(row,job_url=workday.replace("https://","http://"))), "")

    def test_explicit_employer_unavailable_redirect_only(self):
        response = SimpleNamespace(status_code=302,headers={"Location":"/us/en/job-not-found"})
        self.assertTrue(walmart_not_found(URL,response))
        for location in ("/us/en/home", "https://elsewhere.example/us/en/job-not-found", "/us/en/jobs/R-9999"):
            self.assertFalse(walmart_not_found(URL,SimpleNamespace(status_code=302,headers={"Location":location})))
        for status in (200,403,404,429,500):
            self.assertFalse(walmart_not_found(URL,SimpleNamespace(status_code=status,headers=response.headers)))

    def test_close_only_with_explicit_unavailable_evidence(self):
        workday = "https://walmart.wd504.myworkdayjobs.com/WalmartExternal/job/Bellevue-WA/Software-Engineer-III_R-12345"
        row = dict(ROW,job_url=workday,status="Active")
        with patch("tracker.verify_jobs.retrieve",return_value=("Official listing unavailable","")) as get:
            self.assertEqual(verify_row(row,NOW)[1],{"status":"Closed"})
            get.assert_called_once_with(URL)
        with patch("tracker.verify_jobs.retrieve",return_value=("OK",page())):
            self.assertEqual(verify_row(row,NOW)[1]["job_url"],URL)
        with patch("tracker.verify_jobs.retrieve",return_value=("Unverified HTTP 404","")):
            self.assertEqual(verify_row(row,NOW)[1],{"status":"Pending verification"})
        prior=[ROW["job_key"],"Walmart",workday,NOW.isoformat(),"Official listing unavailable","","2026-12-10T00:00:00+00:00"]
        self.assertEqual(len(choose([("Walmart",2,row)],{ROW["job_key"]:prior},NOW)),1)

if __name__=="__main__": unittest.main()
