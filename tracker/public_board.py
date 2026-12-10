"""Opt-in, read-only public listing export. Never serialize private rows wholesale."""
import hashlib
import json
import re
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path
from urllib.parse import urlsplit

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


def load_sources(config):
    if not isinstance(config, dict) or set(config) != {"sources"} or not isinstance(config["sources"], list):
        raise ValueError("Invalid public approval configuration")
    result = {}
    for entry in config["sources"]:
        if not isinstance(entry, dict) or set(entry) != {"company", "source", "listing_prefix", "careers_url", "review"}:
            raise ValueError("Invalid public approval entry")
        company = clean(entry["company"], 100)
        source = clean(entry["source"], 50)
        prefix = safe_url(entry["listing_prefix"])
        career = safe_url(entry["careers_url"])
        if (not company or not source or company in result or not prefix or not career
                or not prefix.path.endswith("/") or prefix.path == "/"
                or not isinstance(entry["review"], str) or not entry["review"].strip()):
            raise ValueError("Invalid or duplicate public approval")
        result[company] = entry
    if not result:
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
    url = row.get("job_url")
    actual = safe_url(url)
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
    return {
        "id": hashlib.sha256(url.encode()).hexdigest()[:32],
        "company": approval["company"], "title": title, "location": location,
        "posted_date": posted.isoformat(), "last_seen_at": seen.isoformat(),
        "job_url": url, "careers_url": approval["careers_url"],
        "remote": row.get("remote") == "Yes",
        "employment_type": employment if employment in TYPES else "",
        "salary": salary,
    }


def snapshot(sources, batches, now):
    jobs, received = {}, set()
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
            job = export_row(dict(zip(headers, fields)), sources[name], now)
            if job:
                jobs[job["id"]] = job
    if received != set(sources):
        raise ValueError("Incomplete approved source batch")
    if len(jobs) > 5000:
        raise ValueError("Public snapshot exceeds listing budget")
    return {"version": 1, "generated_at": now.isoformat(),
            "jobs": sorted(jobs.values(), key=lambda j: (j["posted_date"], j["id"]), reverse=True)}


def main():
    sources = load_sources(json.loads(CONFIG.read_text(encoding="utf-8")))
    from tracker import sheet
    sh = sheet.connect()
    tabs = {ws.title: ws for ws in sh.worksheets()}
    if not set(sources).issubset(tabs):
        raise ValueError("Approved company worksheet missing")
    data = snapshot(sources, sheet.company_values(sh, tabs, sources), datetime.now(timezone.utc))
    payload = json.dumps(data, ensure_ascii=True, separators=(",", ":"))
    if len(payload.encode()) > 2_000_000:
        raise ValueError("Public snapshot exceeds byte budget")
    with tempfile.NamedTemporaryFile(mode="w", dir=OUTPUT.parent, encoding="utf-8", delete=False) as tmp:
        tmp.write(payload + "\n")
        path = Path(tmp.name)
    path.replace(OUTPUT)
    print(f"Public snapshot prepared: {len(data['jobs'])} eligible listings")


if __name__ == "__main__":
    main()
