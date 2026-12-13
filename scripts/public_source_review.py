"""Read-only audit of the public employer directory and source review readiness.

Reports only already-public repository catalog data. It never accesses Sheets,
approves a source, changes a link, enables listing mode or publishes a website.
"""
import ipaddress
import json
import os
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from tracker import catalog
from tracker.link_health import Auditor, CAP, HOST_CAP, MAX_HTTP
from tracker.public_board import load_sources, prefix_board, review_current

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = ROOT / "website/frontend/public-board/src/directory.ts"
CAREERS = ROOT / "website/frontend/src/career-links.ts"
APPROVALS = ROOT / "website/public-board-sources.json"


def name_key(value):
    return re.sub(r"[^a-z0-9]", "", value.casefold().replace("&", "and"))


def parse_json_export(path, marker):
    """Read the checked-in JSON literal without evaluating TypeScript."""
    content = path.read_text(encoding="utf-8")
    if content.count(marker) != 1:
        raise ValueError("Expected exactly one public catalog export")
    data, _ = json.JSONDecoder().raw_decode(content.split(marker, 1)[1].lstrip())
    return data


def directory_host(value):
    if not isinstance(value, str) or not value or len(value) > 1000 or re.search(r"[\s\\%]", value):
        raise ValueError("Invalid directory URL")
    u = urlsplit(value)
    if (u.scheme != "https" or not u.hostname or u.username or u.password or u.port is not None or u.fragment
            or not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", u.netloc)
            or u.hostname.endswith((".local", ".localhost", ".internal"))
            or any(p in (".", "..") for p in u.path.split("/"))):
        raise ValueError("Invalid directory destination")
    try:
        ipaddress.ip_address(u.hostname)
    except ValueError:
        return u.hostname
    raise ValueError("Directory links must be named employer hosts")


def load_directory(directory=DIRECTORY, careers=CAREERS):
    entries = parse_json_export(directory, "export const employers = ")
    reference = parse_json_export(careers, "export const careerPages:Record<string,string> = ")
    if not isinstance(entries, list) or not 0 < len(entries) <= 300 or not isinstance(reference, dict):
        raise ValueError("Invalid public directory")
    names, urls = set(), set()
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {"name", "url", "category"}:
            raise ValueError("Unexpected public directory schema")
        for field in ("name", "category"):
            if (not isinstance(entry[field], str) or not entry[field].strip() or len(entry[field]) > 100
                    or re.search(r"[\x00-\x1f\x7f<>|]", entry[field])):
                raise ValueError("Invalid public directory label")
        key = name_key(entry["name"])
        directory_host(entry["url"])
        if not key or key in names or entry["url"] in urls or reference.get(key) != entry["url"]:
            raise ValueError("Duplicate or unmatched public career link")
        names.add(key)
        urls.add(entry["url"])
    return sorted(entries, key=lambda e: name_key(e["name"]))


def source_candidates(entries, approvals, today):
    """Use candidate catalog board tokens, not guesses or permission evidence."""
    native = {}
    for name, url, source, token, *_ in catalog.rows():
        if source not in catalog.BASE or not token:
            continue
        prefix = url.rstrip("/") + ("/jobs/" if source == "greenhouse" else "/")
        if prefix_board(source, prefix) == token:
            native[name_key(name)] = (source, prefix)
    reviewed = {name_key(name): entry for name, entry in approvals.items()}
    result = []
    for entry in entries:
        key = name_key(entry["name"])
        candidate = native.get(key)
        approved = reviewed.get(key)
        if approved:
            result.append((entry["name"], approved["source"], approved["listing_prefix"],
                           "Review recorded/current" if review_current(approved["review"], today)
                           else "Review expired or not yet current"))
        elif candidate:
            result.append((entry["name"], *candidate, "Candidate — permission review required"))
        else:
            result.append((entry["name"], "", "", "Career link only"))
    # An approved source outside the directory is still visible to the operator.
    for name, entry in sorted(approvals.items()):
        if name_key(name) not in {name_key(e["name"]) for e in entries}:
            result.append((name, entry["source"], entry["listing_prefix"],
                           "Review recorded/current (outside directory)" if review_current(entry["review"], today)
                           else "Review expired or not yet current (outside directory)"))
    return result


def audit_batches(entries):
    """Deterministically cover all links; estimate robots plus page requests."""
    batches = []
    for entry in entries:
        host = directory_host(entry["url"])
        for batch in batches:
            counts = Counter(directory_host(e["url"]) for e in batch)
            if len(batch) < CAP and counts[host] < HOST_CAP and len(batch) + 1 + len(set(counts) | {host}) <= MAX_HTTP:
                batch.append(entry)
                break
        else:
            batches.append([entry])
    return batches


def selected_batch(batches, requested, today):
    if not batches or not isinstance(requested, int) or not 0 <= requested <= len(batches):
        raise ValueError("Select batch 0 (rotation) or an existing 1-based batch")
    return requested or (today.toordinal() // 7) % len(batches) + 1


def audit_links(entries, auditor):
    return [(entry["name"], entry["url"], auditor.check(entry["url"]) or
             "Deferred by host or request budget") for entry in entries]


def safe_cell(value):
    # Only fixed public labels and sanitized public URL columns, never raw HTTP
    # bodies, redirect destinations, review references, or credential values.
    return str(value).replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;").replace("\n", " ")


def report(entries, candidates, index=None, batches=None, outcomes=None, now=None):
    today = (now or datetime.now(timezone.utc)).date()
    approved = sum(status.startswith("Review recorded/current") for *_, status in candidates)
    pending = sum(status.startswith("Candidate") for *_, status in candidates)
    expired = sum(status.startswith("Review expired") for *_, status in candidates)
    lines = ["## Public employer source review", "",
             f"UTC date: {today.isoformat()}. Directory entries: **{len(entries)}**. "
             f"Native ATS candidates awaiting review: **{pending}**. Recorded current reviews: **{approved}**. "
             f"Expired or future reviews: **{expired}**.", "",
             "Directory links match the checked-in career-link catalog. Native boards below are candidates, "
             "not confirmed permission or proof of vacancy availability. No source was enabled or published.", "",
             "| Company | Adapter | Exact candidate/recorded listing prefix | Review state |",
             "| --- | --- | --- | --- |"]
    lines += ["| " + " | ".join(safe_cell(v) for v in row) + " |" for row in candidates]
    if outcomes is None:
        lines += ["", f"Offline-only review. Live checks are divided into {len(batches or [])} bounded batches."]
    else:
        lines += ["", f"### Advisory live link batch {index}/{len(batches)}", "",
                  "Only this batch was attempted. Redirects, robots restrictions, access failures and missing "
                  "responses require human review; no company link is changed or hidden.", "",
                  "| Company | Career page | Result |", "| --- | --- | --- |"]
        lines += ["| " + " | ".join(safe_cell(v) for v in row) + " |" for row in outcomes]
    return "\n".join(lines) + "\n"


def main():
    now = datetime.now(timezone.utc)
    entries = load_directory()
    approvals = load_sources(json.loads(APPROVALS.read_text(encoding="utf-8")), allow_empty=True)
    candidates = source_candidates(entries, approvals, now.date())
    batches = audit_batches(entries)
    index, outcomes = None, None
    if os.environ.get("AUDIT_LINKS") == "true":
        import requests
        index = selected_batch(batches, int(os.environ.get("AUDIT_BATCH") or "0"), now.date())
        auditor = Auditor(requests.get)
        outcomes = audit_links(batches[index-1], auditor)
    result = report(entries, candidates, index, batches, outcomes, now)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as out:
            out.write(result)
    print(result, flush=True)


if __name__ == "__main__":
    main()
