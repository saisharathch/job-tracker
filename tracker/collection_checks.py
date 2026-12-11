"""Read-only quality checks for the generated discovery reports; counts only."""
from collections import Counter
from datetime import datetime, timezone, timedelta
import os
from .listing_urls import safe_listing

from . import sheet, top_matches, daily_digest, posting_freshness

REPORTS = {"Top Matches": top_matches.HEADERS, "Daily Job Digest": daily_digest.HEADERS}


def audit(values, headers, today):
    counts = Counter(rows=0, schema_errors=0, missing_keys=0, duplicates=0,
                     invalid_dates=0, invalid_links=0, missing_identity=0,
                     missing_salary=0, missing_employment=0)
    if not values or values[0] != headers:
        counts["schema_errors"] = 1
        return counts
    seen = set()
    for raw in values[1:]:
        if not any(raw):
            continue
        row = dict(zip(headers, raw))
        counts["rows"] += 1
        key = row.get("job_key", "").strip()
        if not key:
            counts["missing_keys"] += 1
        elif key in seen:
            counts["duplicates"] += 1
        else:
            seen.add(key)
        counts["invalid_dates"] += not posting_freshness.recent(row.get("posted_date"), today)
        counts["invalid_links"] += not safe_listing(row.get("job_url", ""))
        counts["missing_identity"] += not (row.get("company", "").strip() and row.get("title", "").strip())
        if "salary" in headers:
            counts["missing_salary"] += not bool(row.get("salary", "").strip())
        if "employment_type" in headers:
            counts["missing_employment"] += row.get("employment_type", "").strip().lower() in ("", "unknown")
    return counts


def recovery_counts(values, now):
    """Identify source recovery needs without retrying hosts or revealing row data."""
    from .company_directory import HEADERS, records, stamp
    if not values or values[0] != HEADERS:
        return None
    counts = Counter(monitored=0, no_success=0, overdue=0, latest_error=0)
    for row in records(values):
        if row.get("monitoring") not in ("Monitoring", "Indexed target"):
            continue
        counts["monitored"] += 1
        last = stamp(row.get("last_success"))
        if not last or last > now:
            counts["no_success"] += 1
        elif now - last > timedelta(hours=18):
            counts["overdue"] += 1
        if row.get("source_status") in ("Search error / partial", "Partial results", "Indexed search error", "Coverage unconfirmed"):
            counts["latest_error"] += 1
    return counts


def report(sh, today):
    results = {name: audit(sh.worksheet(name).get_all_values(), headers, today)
               for name, headers in REPORTS.items()}
    fields = ("rows", "schema_errors", "missing_keys", "duplicates", "invalid_dates",
              "invalid_links", "missing_identity", "missing_salary", "missing_employment")
    lines = ["## Discovery data quality", "", "| Report | " + " | ".join(fields) + " |",
             "| --- |" + " --- |" * len(fields)]
    for name, count in results.items():
        lines.append("| " + name + " | " + " | ".join(str(count[field]) for field in fields) + " |")
    lines += ["", "Missing salary/employment is an evidence warning; invalid listing links block report publication.",
              "A zero-row report is allowed; quality checks do not establish complete employer coverage."]
    try:
        recovery = recovery_counts(sh.worksheet("Company Directory").get_all_values(), datetime.now(timezone.utc))
    except Exception:
        recovery = None
    lines += ["", "### Employer source recovery", ""]
    if recovery is None:
        lines.append("Source recovery evidence unavailable; check Company Directory.")
    else:
        lines.append(f"Monitored: {recovery['monitored']}; no recorded success: {recovery['no_success']}; "
                     f"last success over 18 hours ago: {recovery['overdue']}; latest search issue: {recovery['latest_error']}.")
        lines.append("Review Company Directory for affected employers. Counts are advisory; no extra paid or automatic retries.")
    summary = "\n".join(lines) + "\n"
    print(summary)
    if path := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as out:
            out.write(summary)
    # Reject structurally invalid published reports; never mutate Sheets to fix them.
    critical = ("schema_errors", "missing_keys", "duplicates", "invalid_dates", "missing_identity", "invalid_links")
    return not any(count[field] for count in results.values() for field in critical)


def main():
    try:
        ok = report(sheet.connect(), datetime.now(timezone.utc).date())
    except Exception:
        raise SystemExit("Discovery quality check could not read the reports; check Sheets access.") from None
    if not ok:
        raise SystemExit("Discovery report quality failed; see aggregate counts above.")


if __name__ == "__main__":
    main()

