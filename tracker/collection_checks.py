"""Read-only quality checks for the generated discovery reports; counts only."""
from collections import Counter
from datetime import datetime, timezone
import os
from urllib.parse import urlsplit

from . import sheet, top_matches, daily_digest, posting_freshness

REPORTS = {"Top Matches": top_matches.HEADERS, "Daily Job Digest": daily_digest.HEADERS}


def safe_listing(value):
    try:
        url = urlsplit(value)
        return url.scheme in ("http", "https") and bool(url.hostname) and not url.username and not url.password
    except (ValueError, TypeError):
        return False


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


def report(sh, today):
    results = {name: audit(sh.worksheet(name).get_all_values(), headers, today)
               for name, headers in REPORTS.items()}
    fields = ("rows", "schema_errors", "missing_keys", "duplicates", "invalid_dates",
              "invalid_links", "missing_identity", "missing_salary", "missing_employment")
    lines = ["## Discovery data quality", "", "| Report | " + " | ".join(fields) + " |",
             "| --- |" + " --- |" * len(fields)]
    for name, count in results.items():
        lines.append("| " + name + " | " + " | ".join(str(count[field]) for field in fields) + " |")
    lines += ["", "Missing salary/employment and invalid listing links are evidence warnings, not proof of source failure.",
              "A zero-row report is allowed; quality checks do not establish complete employer coverage."]
    summary = "\n".join(lines) + "\n"
    print(summary)
    if path := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as out:
            out.write(summary)
    # Reject structurally invalid published reports; never mutate Sheets to fix them.
    critical = ("schema_errors", "missing_keys", "duplicates", "invalid_dates", "missing_identity")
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
