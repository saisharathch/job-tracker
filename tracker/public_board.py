"""Opt-in, read-only public listing export. Never serialize private rows wholesale."""
from collections import Counter
import hashlib
import json
import os
import re
import tempfile
from datetime import date, datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from .link_health import listing_url as native_listing_url, HEADERS as LINK_HEADERS, HOSTS as NATIVE_HOSTS
from .discovery_audit import AUDIT_HEADERS
from .matcher import TECH

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "website/public-board-sources.json"
OUTPUT = ROOT / "website/frontend/public-board/public/jobs.json"
MAX_AGE = timedelta(hours=8)
TYPES = {"full-time", "part-time", "contract", "internship"}


def clean(value, limit):
    if not isinstance(value, str) or len(value) > limit:
        return ""
    if re.search(r"[\x00-\x1f\x7f<>@]|https?://", value, re.I):
        return ""
    return " ".join(value.split())


def safe_url(value):
    if not isinstance(value, str) or len(value) > 1000 or re.search(r"[\s\\%]", value):
        return None
    try:
        u = urlsplit(value)
        if (u.scheme != "https" or not u.hostname or u.username or u.password
                or u.port is not None or u.query or u.fragment
                or not re.fullmatch(r"[a-z0-9.-]+", u.netloc)
                or "." not in u.hostname or any(p in {".", ".."} for p in u.path.split("/"))):
            return None
        return u
    except ValueError:
        return None


def prefix_board(source, listing_prefix):
    """Extract the exact native ATS board identity, never a broad/custom path."""
    prefix = safe_url(listing_prefix)
    if not prefix or prefix.netloc not in NATIVE_HOSTS.get(source, set()):
        return None
    board_pattern = r"([A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*)"
    path_pattern = rf"/{board_pattern}/jobs/" if source == "greenhouse" else rf"/{board_pattern}/"
    match = re.fullmatch(path_pattern, prefix.path)
    return match.group(1) if match else None


def review_dates(review):
    """Validate structured operator evidence without claiming legal approval."""
    if not isinstance(review, dict) or set(review) != {"basis", "reference", "reviewed_on", "review_by"}:
        raise ValueError("Public source review must be structured")
    reference = review["reference"]
    basis = review["basis"]
    if basis not in ("published_terms", "employer_permission"):
        raise ValueError("Public source review basis is unsupported")
    if (not isinstance(reference, str) or len(reference) > 500
            or not (safe_url(reference) or (basis == "employer_permission"
                    and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:-]{2,119}", reference)))):
        raise ValueError("Use a public terms URL or a non-sensitive permission reference")
    dates = []
    for field in ("reviewed_on", "review_by"):
        value = review[field]
        if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("Public source review dates must be ISO calendar days")
        dates.append(date.fromisoformat(value))
    start, deadline = dates
    if not 0 <= (deadline - start).days <= 365:
        raise ValueError("Public source reviews must be renewed within one year")
    return start, deadline


def review_current(review, today):
    try:
        start, deadline = review_dates(review)
        return start <= today <= deadline
    except (TypeError, ValueError):
        return False


def load_sources(config, *, allow_empty=False):
    if not isinstance(config, dict) or set(config) != {"sources"} or not isinstance(config["sources"], list):
        raise ValueError("Invalid public approval configuration")
    result, names, boards = {}, set(), set()
    for entry in config["sources"]:
        if not isinstance(entry, dict) or set(entry) != {"company", "source", "listing_prefix", "careers_url", "review"}:
            raise ValueError("Invalid public approval entry")
        company = clean(entry["company"], 100)
        source = clean(entry["source"], 50)
        board = prefix_board(source, entry["listing_prefix"])
        career = safe_url(entry["careers_url"])
        if (not company or company != entry["company"] or company.casefold() in names
                or not source or source != entry["source"] or not board or not career
                or (source, board.casefold()) in boards):
            raise ValueError("Invalid or duplicate native public approval")
        review_dates(entry["review"])
        result[company] = entry
        names.add(company.casefold())
        boards.add((source, board.casefold()))
    if not result and not allow_empty:
        raise ValueError("No employers approved for public redistribution")
    return result


def timestamp(value):
    try:
        return datetime.strptime(value, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
    except (ValueError, TypeError):
        return None


def export_row(row, approval, now):
    if (row.get("company") != approval["company"] or row.get("source") != approval["source"]
            or row.get("status") != "Active" or row.get("missing_runs") != "0"):
        return None
    seen = timestamp(row.get("last_seen"))
    if not seen or not timedelta(0) <= now - seen <= MAX_AGE:
        return None
    try:
        posted = datetime.strptime(row.get("posted_date", ""), "%Y-%m-%d").date()
    except (TypeError, ValueError):
        return None
    if not 0 <= (now.date() - posted).days < 30:
        return None
    raw_url = row.get("job_url")
    # Only known native ATS identity may remove recognized tracking parameters.
    url = native_listing_url(row) or raw_url
    actual = safe_url(url)
    # Never accept a native ATS path whose board or requisition conflicts with its key.
    if actual and actual.netloc in {host for hosts in NATIVE_HOSTS.values() for host in hosts} and not native_listing_url(row):
        return None
    prefix = safe_url(approval["listing_prefix"])
    if not actual or actual.netloc != prefix.netloc or not actual.path.startswith(prefix.path) or actual.path == prefix.path:
        return None
    title = clean(row.get("title"), 180)
    location = clean(row.get("location"), 600)
    if not title or not location:
        return None
    employment = row.get("employment_type", "")
    salary = clean(row.get("salary"), 120)
    # Only publish numeric USD compensation evidence, not arbitrary cell text.
    if not re.fullmatch(r"(?:USD |US)?\$[\d,.kK]+(?:\s*[-–—]\s*(?:USD |US)?\$?[\d,.kK]+)?(?:\s*(?:/|per )?(?:year|yr|hour|hr|annum))?", salary, re.I):
        salary = ""
    # Only fixed, employer-derived labels are exported. Never copy resume matches,
    # descriptions, notes, or free-form experience/sponsorship text.
    skills = sorted({label.strip() for label in (row.get("tech_stack") or "").split(",")
                     if label.strip() in TECH})
    sponsorship = {"Available (stated)": "stated", "Not available": "unavailable"}.get(
        row.get("sponsorship"), "")
    level = row.get("seniority", "")
    if level not in {"Intern", "Junior", "Senior", "Staff", "Lead", "Principal"}:
        level = ""  # The collector's default "Mid" is not explicit seniority evidence.
    return {
        "id": hashlib.sha256(url.encode()).hexdigest()[:32],
        "company": approval["company"], "title": title, "location": location,
        "posted_date": posted.isoformat(), "last_seen_at": seen.isoformat(),
        "job_url": url, "careers_url": approval["careers_url"],
        "remote": row.get("remote") == "Yes",
        "employment_type": employment if employment in TYPES else "",
        "salary": salary, "skills": skills, "sponsorship": sponsorship, "level": level,
    }


def reviewed_links(values, now):
    """Recent repeated exact-link evidence is a public publishing hold, not closure."""
    if not values or values[0] != LINK_HEADERS:
        raise ValueError("Unexpected link review report schema")
    result = set()
    for row in values[1:]:
        if len(row) != len(LINK_HEADERS) or row[4] != "Review repeated missing" or row[5] != "2":
            continue
        try:
            checked = datetime.fromisoformat(row[3])
            if checked.tzinfo and timedelta(0) <= now - checked <= timedelta(days=2):
                result.add((row[0], row[2]))
        except (ValueError, TypeError):
            continue
    return result


def collection_evidence(sources, registry, audit, now):
    """A current complete direct-board run must agree with the enabled registry.

    Indexed/cached/custom observations do not yet provide this run identity.
    Withhold those sources from the public catalog; private discovery is unchanged.
    """
    if not audit or audit[0] != AUDIT_HEADERS:
        raise ValueError("Public collection evidence header mismatch")
    registered, duplicates = {}, set()
    for company in registry:
        name = company.get("company")
        if name in registered:
            duplicates.add(name)
        registered[name] = company
    observed, repeated = {}, set()
    for raw in audit[1:]:
        if not any(raw):
            continue
        row = dict(zip(AUDIT_HEADERS, raw))
        name = row.get("company")
        if name in observed:
            repeated.add(name)
        observed[name] = row
    ready, counts = {}, Counter()
    for name, approval in sources.items():
        source = approval["source"]
        configured = registered.get(name, {})
        row = observed.get(name, {})
        seen = timestamp(row.get("run_utc"))
        if source not in NATIVE_HOSTS:
            counts["unsupported"] += 1
        elif name in duplicates or name in repeated:
            counts["ambiguous"] += 1
        elif not configured.get("enabled") or configured.get("ats_type") != source or not configured.get("board_token"):
            counts["not_enabled_or_mismatched"] += 1
        elif prefix_board(source, approval.get("listing_prefix")) != configured["board_token"]:
            counts["prefix_board_mismatch"] += 1
        elif not review_current(approval.get("review"), now.date()):
            counts["review_not_current"] += 1
        elif (row.get("ats") != source or not seen or not timedelta(0) <= now - seen <= MAX_AGE
              or row.get("collection_status") not in ("Collected", "No records returned")
              or row.get("coverage_note") != "Adapter marked complete; not independent website reconciliation"
              or row.get("error", "").strip()):
            counts["no_current_complete_run"] += 1
        else:
            counts["ready"] += 1
            if row.get("collection_status") == "Collected":
                ready[name] = (source, configured["board_token"], seen)
            else:
                counts["complete_empty"] += 1
    return ready, counts


def verified_batches(batches, evidence, counts):
    """Only rows observed in the exact accepted collection generation may export."""
    for name, values in batches:
        if not values or not {"job_key", "source", "last_seen", "job_url"}.issubset(values[0]):
            raise ValueError("Public evidence row schema mismatch")
        header = values[0]
        accepted = [header]
        for raw in values[1:]:
            if not any(raw):
                continue
            row = dict(zip(header, raw))
            run = evidence.get(name)
            if run:
                source, board, seen = run
                if (row.get("source") == source and timestamp(row.get("last_seen")) == seen
                        and row.get("job_key", "").startswith(f"{source}:{board}:")
                        and native_listing_url(row)):
                    accepted.append(raw)
                    continue
            counts["rows_without_current_evidence"] += 1
        yield name, accepted


def snapshot(sources, batches, now, held=()):
    jobs, received, conflicts = {}, set(), set()
    # A broken exact destination must not reappear via a duplicate key.
    held_urls = {url for _, url in held}
    for name, values in batches:
        if name not in sources or name in received or not values:
            raise ValueError("Unexpected public source response")
        received.add(name)
        headers = values[0]
        required = {"company", "source", "status", "missing_runs", "last_seen",
                    "posted_date", "job_url", "title", "location"}
        if not required.issubset(headers) or len(headers) != len(set(headers)):
            raise ValueError("Public source header mismatch")
        for fields in values[1:]:
            row = dict(zip(headers, fields))
            job = export_row(row, sources[name], now)
            if not job or job["job_url"] in held_urls:
                continue
            key = job["id"]
            previous = jobs.get(key)
            if previous and previous["company"] != job["company"]:
                conflicts.add(key)
            # Keep deterministic freshest evidence; preserve earliest supplied posting day.
            if previous:
                earlier = min(job["posted_date"], previous["posted_date"])
                rank = lambda item: (item["last_seen_at"], bool(item["salary"]) + bool(item["employment_type"]),
                                     json.dumps(item, sort_keys=True))
                job = max((job, previous), key=rank).copy()
                job["posted_date"] = earlier
            jobs[key] = job
    if received != set(sources):
        raise ValueError("Incomplete approved source batch")
    for key in conflicts:
        jobs.pop(key, None)
    if len(jobs) > 5000:
        raise ValueError("Public snapshot exceeds listing budget")
    return {"version": 2, "generated_at": now.isoformat(),
            "jobs": sorted(jobs.values(), key=lambda j: (j["posted_date"], j["id"]), reverse=True)}


def main():
    sources = load_sources(json.loads(CONFIG.read_text(encoding="utf-8")))
    from tracker import sheet
    sh = sheet.connect()
    tabs = {ws.title: ws for ws in sh.worksheets()}
    if not set(sources).issubset(tabs):
        raise ValueError("Approved company worksheet missing")
    now = datetime.now(timezone.utc)
    held = reviewed_links(tabs["Job Link Health"].get_all_values(), now) if "Job Link Health" in tabs else set()
    if "Discovery Audit" not in tabs or "Companies" not in tabs:
        raise ValueError("Public collection evidence worksheets missing")
    evidence, counts = collection_evidence(sources, sheet.read_companies(tabs["Companies"]),
                                            tabs["Discovery Audit"].get_all_values(), now)
    batches = verified_batches(sheet.company_values(sh, tabs, sources), evidence, counts)
    data = snapshot(sources, batches, now, held)
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":"))
    if len(payload.encode()) > 2_000_000:
        raise ValueError("Public snapshot exceeds byte budget")
    with tempfile.NamedTemporaryFile(mode="w", dir=OUTPUT.parent, encoding="utf-8", delete=False) as tmp:
        tmp.write(payload + "\n")
        path = Path(tmp.name)
    path.replace(OUTPUT)
    message = (f"Public snapshot prepared: {len(data['jobs'])} eligible listings; "
               f"approved employers={len(sources)}, current complete runs={counts['ready']}, "
               f"unsupported sources={counts['unsupported']}, ambiguous={counts['ambiguous']}, "
               f"disabled or mismatched={counts['not_enabled_or_mismatched']}, "
               f"prefix board mismatch={counts['prefix_board_mismatch']}, "
               f"review not current={counts['review_not_current']}, "
               f"no current complete run={counts['no_current_complete_run']}, "
               f"rows without current evidence={counts['rows_without_current_evidence']}.")
    print(message, flush=True)
    if summary := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary, "a", encoding="utf-8") as out:
            out.write("\n### Public listing quality\n\n" + message + "\n")


if __name__ == "__main__":
    main()
