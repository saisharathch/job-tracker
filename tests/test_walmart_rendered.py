"""Walmart's rendered UI is valid evidence when structured data is absent."""
from datetime import datetime, timezone
from unittest.mock import patch
from tracker.walmart_official import rendered_post
from tracker.verify_jobs import verify_row, choose

URL="https://careers.walmart.com/us/en/jobs/R-12345"
TITLE="Senior Software Engineer"
NOW=datetime(2026,12,10,15,tzinfo=timezone.utc)
TEXT="\n".join([TITLE,"Denver, CO","R-12345","$100,000 - $150,000/yr",
    "What you'll do...","Develop Java and Spring Boot services and software APIs. "*15,
    "Minimum Qualifications...","5 years of software development experience.",
    "Primary Location...","55 Example St, Denver, CO, United States of America"])
ROW={"job_key":"workday:walmart:R-12345","company":"Walmart","job_url":URL,
    "title":TITLE,"status":"Pending verification","tracking_status":"New","posted_date":"2026-12-08"}

def test_rendered_exact_identity_and_apply():
    post=rendered_post(URL,TITLE,TEXT,True)
    assert post["identifier"]["value"]=="R-12345"
    assert post["datePosted"]==""
    assert "Denver" in post["jobLocation"]["address"]
    assert not rendered_post(URL,TITLE,TEXT,False)
    assert not rendered_post(URL,TITLE,TEXT.replace("R-12345","R-99999"),True)
    assert not rendered_post(URL,"Unrelated role",TEXT,True)
    assert not rendered_post(URL,TITLE,TEXT.replace("United States of America","Canada").replace("Denver, CO","Toronto, Ontario"),True)

def test_rendered_verification_retains_real_posting_date_and_url():
    post=rendered_post(URL,TITLE,TEXT,True)
    with patch("tracker.verify_jobs.retrieve",return_value=("OK","<html>App shell</html>")), \
         patch("tracker.walmart_official.render_for_verification",return_value=("Rendered job verified",post)):
        outcome,result,_=verify_row(ROW,NOW)
    assert outcome.startswith("Description verified")
    assert result["status"]=="Active"
    assert result["job_url"]==URL
    assert "posted_date" not in result
    assert "Apply now visible" in result["match_reason"]

def test_no_bypass_for_rate_limit():
    with patch("tracker.verify_jobs.retrieve",return_value=("Access deferred HTTP 429","")), \
         patch("tracker.walmart_official.render_for_verification") as browser:
        assert verify_row(ROW,NOW)[1]=={}
        browser.assert_not_called()

def test_recent_candidates_prioritized():
    old={**ROW,"job_key":"workday:walmart:R-10000","job_url":"https://careers.walmart.com/us/en/jobs/R-10000","posted_date":"2026-09-01"}
    assert choose([("Walmart",2,old),("Walmart",3,ROW)],{},NOW)[0][2]["job_key"]==ROW["job_key"]


def test_prior_structured_only_failure_retried_immediately():
    state={ROW["job_key"]:[ROW["job_key"],"Walmart",URL,"2026-12-10T12:00:00+00:00","No matching structured description","","2026-12-12T12:00:00+00:00"]}
    assert choose([("Walmart",2,ROW)],state,NOW)
