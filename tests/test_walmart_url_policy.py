"""Walmart's discovery listings require a current official requisition URL."""
from datetime import date
from tracker import posting_freshness, sheet
from tracker.listing_urls import walmart_official_url

NOW="2026-12-10 15:00"
KEY="workday:walmart:R-2709824"
OLD="https://walmart.wd504.myworkdayjobs.com/WalmartExternal/job/Bellevue-WA/Software-Engineer-III_R-2709824"
NEW="https://careers.walmart.com/us/en/jobs/R-2709824"
ROW={"company":"Walmart","job_key":KEY,"job_url":OLD,"title":"Software Engineer III",
     "posted_date":"2026-12-09","last_seen":NOW,"status":"Active","tracking_status":"New","notes":"keep"}

def test_exact_requisition():
    assert walmart_official_url(ROW)==NEW
    assert not walmart_official_url(dict(ROW,job_key="workday:walmart:R-10"))
    assert not walmart_official_url(dict(ROW,job_url=OLD.replace(".com/",".com.example/")))

def test_unverified_not_advertised():
    today=date(2026,12,10)
    assert not posting_freshness.available(ROW,today)
    assert not posting_freshness.available(dict(ROW,job_url=NEW,status="Pending verification"),today)
    assert not posting_freshness.available(dict(ROW,job_url=NEW,last_seen="2026-12-07 15:00"),today)
    assert posting_freshness.available(dict(ROW,job_url=NEW),today)
    assert posting_freshness.available(dict(ROW,company="Other"),today)

def test_workday_does_not_activate_or_overwrite_verified_url():
    assert sheet.plan_changes([], {KEY:ROW}, set(),NOW)[1][0]["status"]=="Pending verification"
    prior=dict(ROW,job_url=NEW,last_seen="2026-12-09 13:00")
    update=sheet.plan_changes([(2,prior)],{KEY:ROW},set(),NOW)[0][0][1]
    assert update["job_url"]==NEW
    assert update["last_seen"]==prior["last_seen"]
    assert update["status"]=="Active"
    confirmed=sheet.plan_changes([(2,ROW)],{KEY:dict(ROW,job_url=NEW)},set(),NOW)[0][0][1]
    assert confirmed["status"]=="Active"
    assert confirmed["job_url"]==NEW
    assert confirmed["last_seen"]==NOW
