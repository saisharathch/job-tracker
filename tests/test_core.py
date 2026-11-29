from tracker.matcher import classify, match_jd
from tracker.adapters import detect_ats, clean_html
from tracker.sheet import plan_changes
from tracker.config import HEADERS


def test_title_and_jd_is_tier1():
    m = classify("Senior Software Engineer II", "We use React, TypeScript and Node.js with PostgreSQL.")
    assert m["match_tier"] == 1 and m["seniority"] == "Senior" and m["role_type"] == "Full-stack"

def test_title_only_is_tier2():
    assert classify("Backend Engineer", "Join our mission to help the world.")["match_tier"] == 2

def test_jd_only_is_tier3():
    m = classify("Data Engineer", "Build pipelines in Python and SQL.")
    assert m["match_tier"] == 3

def test_excluded_title_not_tier3():
    assert classify("Sales Engineer", "You know React and Node.js well.") is None

def test_nice_to_have_downweighted():
    assert classify("Marketing Manager", "Run campaigns.\nNice to have: some Python.") is None

def test_word_boundaries():
    assert "Java" not in match_jd("Strong JavaScript skills")["hits"]
    assert "React" not in match_jd("You must react quickly to incidents")["hits"]

def test_go_needs_context():
    assert "Go" not in match_jd("Let's go build things, go team")["hits"]
    assert "Go" in match_jd("Experience with Golang or Python, Go")["hits"]

def test_titles():
    for t in ["Frontend Developer", "Full Stack Engineer", "Senior Developer", "SDE II",
              "React Engineer", "Staff Software Engineer, Payments"]:
        assert classify(t, "")["match_tier"] == 2, t
    assert classify("Developer Advocate", "") is None

def test_detect_ats():
    assert detect_ats("https://boards.greenhouse.io/stripe") == ("greenhouse", "stripe")
    assert detect_ats("https://job-boards.greenhouse.io/acme/jobs/1") == ("greenhouse", "acme")
    assert detect_ats("https://jobs.ashbyhq.com/ramp") == ("ashby", "ramp")
    assert detect_ats("https://jobs.lever.co/palantir") == ("lever", "palantir")
    assert detect_ats("https://example.com/careers") == ("", "")

def test_clean_html_greenhouse_escaped():
    assert "React" in clean_html("&lt;p&gt;We use &lt;b&gt;React&lt;/b&gt;&lt;/p&gt;")


def _row(key, company="Acme", **kw):
    d = {h: "" for h in HEADERS}
    d.update(job_key=key, company=company, status="Active", missing_runs=0, first_seen="d0", **kw)
    return d

def test_upsert_new_seen_missing_closed():
    existing = [(2, _row("a", tracking_status="Applied", notes="mine")), (3, _row("b"))]
    # run 1: 'a' still there, 'b' gone, 'c' new
    cur = {"a": _row("a"), "c": _row("c")}
    ups, apps, st = plan_changes(existing, cur, {"Acme"}, "d1")
    assert st == {"new": 1, "still_active": 1, "closed": 0}
    b = dict(ups)[3]; assert b["missing_runs"] == 1 and b["status"] == "Active"
    assert dict(ups)[2]["first_seen"] == "d0"
    assert apps[0]["tracking_status"] == "New"
    # run 2: 'b' missing again -> Closed
    existing2 = [(3, {**b})]
    ups, _, st = plan_changes(existing2, {}, {"Acme"}, "d2")
    assert dict(ups)[3]["status"] == "Closed" and st["closed"] == 1

def test_failed_company_never_closes_jobs():
    ups, _, st = plan_changes([(2, _row("a"))], {}, set(), "d1")
    assert ups == [] and st["closed"] == 0

def test_reopen():
    old = _row("a"); old.update(status="Closed", missing_runs=2)
    ups, _, _ = plan_changes([(2, old)], {"a": _row("a")}, {"Acme"}, "d3")
    assert dict(ups)[2]["status"] == "Active" and dict(ups)[2]["missing_runs"] == 0


# ---- filters ----
from tracker.filters import location_ok, no_sponsorship

def test_location_us_kept():
    for l in ["San Francisco, CA", "New York", "Remote - US", "Remote, United States", "Austin, TX",
              "Remote", "", "Seattle, WA; London, UK", "USA - Remote"]:
        assert location_ok(l), l

def test_location_foreign_dropped():
    for l in ["Toronto, ON, CA", "Remote - Canada", "London, UK", "Bengaluru, India", "Berlin",
              "Remote, EMEA", "Dublin, Ireland"]:
        assert not location_ok(l), l

def test_no_sponsorship_detected():
    for t in ["We are unable to sponsor work visas for this role.",
              "No visa sponsorship is available.",
              "This position does not offer immigration sponsorship.",
              "Candidates must be authorized to work in the US without sponsorship.",
              "Applicants must not now or in the future require sponsorship.",
              "Sponsorship is not available for this position.",
              "We cannot sponsor H-1B visas at this time."]:
        assert no_sponsorship(t), t

def test_sponsorship_ok_not_flagged():
    for t in ["We offer visa sponsorship for qualified candidates.",
              "H-1B sponsorship available.",
              "We do not sponsor events, but we love meetups.",
              "Build React apps with Node.js."]:
        assert not no_sponsorship(t), t


# ---- aggregators / custom / dedupe (sample rows copied from real actor output) ----
from tracker import aggregators, custom, config
from tracker.dedupe import dedupe, norm

INDEED_FLAT = {"key": "d4b5a06dc8e1eb51", "title": "Senior Software Engineer",
    "url": "https://www.indeed.com/viewjob?jk=d4b5a06dc8e1eb51", "datePublished": "2026-11-29T19:08:22.674Z",
    "location.city": "Remote", "location.admin1Code": "", "location.countryCode": "US", "employer.name": None,
    "baseSalary.min": 150000, "baseSalary.max": 200000, "baseSalary.currencyCode": "USD",
    "baseSalary.unitOfWork": "YEAR",
    "description.text": "Strong skills in Swift, Java and C# / .NET. REST APIs. Nice to have: React."}

def test_indeed_flat_and_nested():
    nested = {"key": "k1", "title": "Backend Engineer", "url": "u",
              "location": {"city": "Austin", "admin1Code": "TX", "countryCode": "US"},
              "employer": {"name": "Acme"}, "description": {"text": "Python Django"},
              "baseSalary": {"min": 100, "max": 200, "currencyCode": "USD", "unitOfWork": "HOUR"}}
    j = aggregators.normalize_indeed(nested)
    assert j.company == "Acme" and j.location == "Austin, TX, US" and j.salary == "$100-$200/hour"
    j = aggregators.normalize_indeed(INDEED_FLAT)
    assert j.company.startswith("Unknown") and j.remote and j.salary == "$150,000-$200,000/year"
    assert j.key == "indeed:us:d4b5a06dc8e1eb51" and filters_ok(j.location)

def filters_ok(loc):
    from tracker.filters import location_ok
    return location_ok(loc)

def test_hiringcafe_pin_skipped_and_real_kept():
    pin = {"id": "hc-pin-x", "source": "hiring_cafe_pin", "applyUrl": "", "title": "Founding Engineer"}
    real = {"id": "avature___jobs.siemens.com___528195", "source": "avature",
            "applyUrl": "https://jobs.siemens.com/en_US/externaljobs/JobDetail/528195",
            "title": "Software Engineer - Senior", "isExpired": False, "workplaceType": "Hybrid",
            "salaryMin": 141918, "salaryMax": 233300, "salaryCurrency": "USD", "salaryFrequency": "Yearly",
            "companyName": "Siemens Industry Software Inc.", "workplaceCities": ["Mason, Ohio, US"],
            "description": "<p>Node.js, React, Angular</p>"}
    assert aggregators.normalize_hiringcafe(pin) is None
    j = aggregators.normalize_hiringcafe(real)
    assert j.location == "Mason, Ohio, US" and "React" in j.description and not j.remote
    assert classify(j.title, j.description)["match_tier"] == 1

JOB_LD = """<html><script type="application/ld+json">{"@context":"https://schema.org","@type":"JobPosting",
"title":"Senior Backend Engineer","description":"&lt;p&gt;Python and Django, PostgreSQL&lt;/p&gt;",
"datePosted":"2026-11-20","identifier":{"@type":"PropertyValue","value":"R-77"},
"jobLocation":{"@type":"Place","address":{"addressLocality":"Austin","addressRegion":"TX","addressCountry":"US"}},
"baseSalary":{"@type":"MonetaryAmount","currency":"USD","value":{"minValue":150000,"maxValue":190000,"unitText":"YEAR"}}}
</script></html>"""

def test_jsonld_parse():
    (p,) = custom.parse_jsonld(JOB_LD)
    j = custom.to_job(p, "https://acme.com/careers/jobs/77", "Acme")
    assert j.id == "R-77" and j.location == "Austin, TX, US" and "Django" in j.description
    assert j.salary == "$150,000-$190,000/year" and j.key == "custom:acme.com:R-77"

def test_jsonld_graph_and_expired():
    html = ('<script type="application/ld+json">{"@graph":[{"@type":"WebSite"},{"@type":"JobPosting",'
            '"title":"Old","validThrough":"2020-01-01","description":"x"}]}</script>')
    (p,) = custom.parse_jsonld(html)
    assert custom.to_job(p, "https://a.com/j/1", "A") is None

def test_embedded_ats_detection():
    assert custom.detect_embedded('<iframe src="https://boards.greenhouse.io/embed/job_board?for=acme">') == ("greenhouse", "acme")
    assert custom.detect_embedded('<script src="https://boards.greenhouse.io/embed/job_board/js?for=acme2">') == ("greenhouse", "acme2")
    assert custom.detect_embedded('<a href="https://jobs.lever.co/foo/123">') == ("lever", "foo")
    assert custom.detect_embedded("<html>nothing</html>") == ("", "")

def test_fetch_custom_follows_links(monkeypatch):
    pages = {"https://acme.com/careers": '<a href="/careers/jobs/1">a</a><a href="/careers/jobs/2">b</a>'
                                          '<a href="/careers/jobs/3">c</a><a href="/about">x</a><a href="/logo.png">',
             "https://acme.com/careers/jobs/1": JOB_LD,
             "https://acme.com/careers/jobs/2": JOB_LD.replace("R-77", "R-78"),
             "https://acme.com/careers/jobs/3": "<html>no data</html>"}
    monkeypatch.setattr(custom, "_fetch_text", lambda u: pages[u])
    monkeypatch.setattr(custom, "allowed", lambda u: True)
    jobs = custom.fetch_custom("https://acme.com/careers", "Acme")
    assert sorted(j.id for j in jobs) == ["R-77", "R-78"]

def test_fetch_custom_js_page_raises(monkeypatch):
    monkeypatch.setattr(custom, "_fetch_text", lambda u: "<html><div id=app></div></html>")
    monkeypatch.setattr(custom, "allowed", lambda u: True)
    monkeypatch.setattr(custom, "sitemap_job_urls", lambda b: [])
    import pytest
    with pytest.raises(ValueError):
        custom.fetch_custom("https://x.com/careers", "X")

def _r(source, key, company="Stripe", title="Software Engineer", loc="San Francisco, CA"):
    return {"job_key": key, "company": company, "title": title, "location": loc, "source": source}

def test_dedupe_prefers_company_ats():
    cur = {"indeed:us:1": _r("indeed", "indeed:us:1", "Stripe, Inc."),
           "greenhouse:stripe:9": _r("greenhouse", "greenhouse:stripe:9"),
           "hiringcafe:cafe:5": _r("hiringcafe", "hiringcafe:cafe:5", loc="San Francisco, CA, US")}
    kept, skipped = dedupe(cur, [])
    assert list(kept) == ["greenhouse:stripe:9"] and skipped == 2

def test_dedupe_against_existing_sheet_rows():
    existing = [(2, {**_r("greenhouse", "greenhouse:stripe:9"), "status": "Active"})]
    kept, skipped = dedupe({"indeed:us:1": _r("indeed", "indeed:us:1")}, existing)
    assert kept == {} and skipped == 1
    kept, _ = dedupe({"greenhouse:stripe:9": _r("greenhouse", "greenhouse:stripe:9")}, existing)
    assert len(kept) == 1                                    # same job still updates

def test_aggregator_rows_close_by_age_only():
    old = _row("indeed:us:1", company="Zed", source="indeed", last_seen="2026-10-01 10:00")
    fresh = _row("hiringcafe:cafe:2", company="Zed", source="hiringcafe", last_seen="2026-11-25 10:00")
    ups, _, st = plan_changes([(2, old), (3, fresh)], {}, {"Zed"}, "2026-11-29 10:00")
    assert st["closed"] == 1 and dict(ups)[2]["status"] == "Closed" and 3 not in dict(ups)
    # an ATS success for the same company name must not close aggregator rows that are fresh
