from datetime import date
from tracker.collection_checks import audit, safe_listing

HEADERS = ["job_key", "company", "title", "posted_date", "job_url", "salary", "employment_type"]
TODAY = date(2026, 12, 9)


def test_counts_do_not_confuse_unknown_pay_with_corrupt_rows():
    row = ["id", "Example", "Engineer", "2026-12-08", "https://example.com/job", "", "unknown"]
    counts = audit([HEADERS, row, row, ["", "", "", "2026-11-01", "javascript:bad"]], HEADERS, TODAY)
    assert counts["rows"] == 3
    assert counts["duplicates"] == counts["missing_keys"] == counts["invalid_dates"] == 1
    assert counts["invalid_links"] == counts["missing_identity"] == 1
    assert counts["missing_salary"] == counts["missing_employment"] == 3


def test_schema_empty_report_and_link_policy():
    assert audit([], HEADERS, TODAY)["schema_errors"] == 1
    assert audit([HEADERS], HEADERS, TODAY)["rows"] == 0
    for link in ("https://example.com/job", "http://example.com/job"):
        assert safe_listing(link)
    for link in ("", "https://", "javascript:bad", "https://user:pass@example.com"):
        assert not safe_listing(link)
