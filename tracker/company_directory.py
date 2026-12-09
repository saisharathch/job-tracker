"""Compact, private employer monitoring report derived from existing collection evidence."""
from collections import Counter
from datetime import datetime, timedelta, timezone

NAME = "Company Directory"
HEADERS = ["company", "careers_url", "monitoring", "source", "source_status",
           "available_jobs", "new_24h", "pending_verification", "last_attempt",
           "last_success", "schedule", "reported_at"]
TARGET_LOG = "Target discovery log"
TARGET_LOG_HEADERS = ["company", "last_attempt_utc", "outcome"]


def records(values):
    return [dict(zip(values[0], row)) for row in values[1:] if any(row)] if values else []


def stamp(value):
    """Collection timestamps are UTC. Date-only values cannot prove a 24h window."""
    try:
        value = str(value).strip()
        if len(value) < 16:
            return None
        dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc) if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except (ValueError, OverflowError):
        return None


def build(companies, candidates, indexed, jobs, read_names, audit, indexed_log, previous, now):
    from .snapshot_reads import browse_rows

    key = lambda name: str(name or "").strip().casefold()
    registered = {key(c["company"]): c for c in companies if c["company"]}
    read_keys = {key(n) for n in read_names}
    counts, new, pending = Counter(), Counter(), Counter()
    for row in browse_rows([(r.get("company"), i, r) for i, r in enumerate(jobs)], now.date()):
        k = key(row.get("company"))
        if k not in registered or not registered[k]["enabled"]:
            continue
        counts[k] += 1
        first = stamp(row.get("first_seen"))
        if first and now - timedelta(hours=24) <= first <= now:
            new[k] += 1
        if row.get("status") == "Pending verification":
            pending[k] += 1

    prior = {key(r.get("company")): r for r in previous}
    evidence = {}
    def observe(k, when, status, success):
        when = stamp(when)
        if not when or when > now:
            return
        old = evidence.get(k)
        last_success = old[2] if old else None
        if success and (last_success is None or when > last_success):
            last_success = when
        if old is None or when >= old[0]:
            evidence[k] = (when, status, last_success)
        else:
            evidence[k] = (old[0], old[1], last_success)

    for r in audit:
        if r.get("ats") == "indexed":
            continue
        status = r.get("collection_status", "")
        complete = r.get("coverage_note", "").startswith("Adapter marked complete")
        success = complete and status in {"Collected", "No records returned"}
        label = ("Search completed" if success else "Partial results" if status == "Collected"
                 else "Search error / partial" if status == "Error / partial" else "Coverage unconfirmed")
        observe(key(r.get("company")), r.get("run_utc"), label, success)
    for r in indexed_log:
        # Cache-only refreshes are not employer search attempts.
        outcome = str(r.get("outcome", ""))
        if not outcome or outcome == "Cached only":
            continue
        success = outcome.endswith("Search OK")
        observe(key(r.get("company")), r.get("last_attempt_utc"),
                "Indexed search completed" if success else "Indexed search error", success)

    all_names = {key(n): (n, url, "Candidate") for n, url in candidates.items()}
    all_names.update({key(n): (n, url, "Indexed target") for n, url in indexed.items()})
    for k, c in registered.items():
        all_names[k] = (c["company"], c["careers_url"], "Monitoring" if c["enabled"] else "Disabled")

    result = []
    for k, (name, url, monitoring) in all_names.items():
        c = registered.get(k, {})
        ats = c.get("ats_type", "")
        indexed_only = ats == "indexed" or monitoring == "Indexed target"
        source = ("Official index" if indexed_only else "Workday + official index" if k == "walmart"
                  else ats or ("Greenhouse candidate" if monitoring == "Candidate" else "Custom / auto-detect"))
        schedule = ("indexed" if indexed_only else "direct+indexed" if k == "walmart" else "direct") if monitoring in {"Monitoring", "Indexed target"} else ""
        # Preserve past successful attempts across later failed/incomplete runs.
        old = prior.get(k, {})
        last_attempt = stamp(old.get("last_attempt"))
        last_success = stamp(old.get("last_success"))
        status = old.get("source_status") or "No search evidence yet"
        if status in {"Monitoring disabled", "Awaiting board verification"}:
            status = "Historical evidence only" if last_attempt else "No search evidence yet"
        if k in evidence:
            attempt, label, success = evidence[k]
            if last_attempt is None or attempt >= last_attempt:
                last_attempt, status = attempt, label
            if success and (last_success is None or success > last_success):
                last_success = success
        if monitoring == "Disabled":
            status = "Monitoring disabled"
        elif monitoring == "Candidate":
            status = "Awaiting board verification"
        elif not last_attempt:
            status = "No search evidence yet"
        known = monitoring == "Monitoring" and k in read_keys
        result.append([name, url, monitoring, source, status,
                       counts[k] if known else "", new[k] if known else "", pending[k] if known else "",
                       last_attempt.isoformat() if last_attempt else "", last_success.isoformat() if last_success else "",
                       schedule, now.isoformat()])
    priority = {"Monitoring": 0, "Indexed target": 1, "Candidate": 2, "Disabled": 3}
    return sorted(result, key=lambda r: (priority[r[2]], r[0].casefold()))


def publish(sh, tabs, jobs, read_names, now=None):
    from . import sheet, expansion, onboard, bulk_index, company_index
    now = now or datetime.now(timezone.utc)
    companies = sheet.read_companies(tabs["Companies"])
    candidates = {n: "" for n, _ in (*expansion.CANDIDATES, *onboard.BATCH)}
    indexed = {n: url for n, url, _, _ in bulk_index.COMPANIES}
    indexed.update({"Target": company_index.TARGET["home"],
                    "Walmart": "https://careers.walmart.com/us/en/home/careers-areas/technology/"})
    def read(name):
        return records(tabs[name].get_all_values()) if name in tabs else []
    rows = build(companies, candidates, indexed, jobs, read_names, read("Discovery Audit"),
                 read("Bulk discovery log") + read(TARGET_LOG), read(NAME), now)
    sheet.refresh_view(sh, NAME, HEADERS, rows)
    print(f"Company directory: {len(rows)} employer entries", flush=True)
