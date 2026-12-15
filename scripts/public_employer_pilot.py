"""Operator-only employer evidence and bounded aggregate dry-run; never publishes."""
import argparse
from collections import Counter
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path
import time
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from scripts.public_source_onboarding import candidate_inventory, identity, review_state, select_batch
from scripts.public_source_review import APPROVALS, safe_cell
from tracker.link_health import listing_url, HOSTS
from tracker.posting_dates import exact
from tracker.public_board import OUTPUT, clean, load_sources, prefix_board, review_dates, safe_url

CONFIG = APPROVALS.with_name("public-source-pilot.json")
API = {"greenhouse": "https://boards-api.greenhouse.io/v1/boards/{}/jobs",
       "ashby": "https://api.ashbyhq.com/posting-api/job-board/{}"}
SCOPE = "aggregate_dry_run_collection"
AGENT = "job-tracker/1.0"
HTTP_CAP = 7
BODY_CAP = 2 * 1024 * 1024
ROBOTS_CAP = 128_000
SAMPLE_CAP = 50
INTERVAL = 2


def load_pilot(config, candidates):
    if (not isinstance(config, dict) or set(config) != {"version", "pilot_companies", "evidence"}
            or type(config["version"]) is not int or config["version"] != 1
            or not isinstance(config["pilot_companies"], list)
            or not isinstance(config["evidence"], list) or len(config["evidence"]) > 10):
        raise ValueError("Invalid pilot configuration")
    names = config["pilot_companies"]
    by_name = {c["company"]: c for c in candidates if c["source"] in API}
    if (not 5 <= len(names) <= 10 or any(not isinstance(n, str) or n not in by_name for n in names)
            or len(set(names)) != len(names)):
        raise ValueError("Choose 5–10 distinct supported candidates")
    records = {}
    for record in config["evidence"]:
        if (not isinstance(record, dict) or set(record) != {
                "company", "source", "listing_prefix", "careers_url", "identity_review", "collection_review"}):
            raise ValueError("Invalid pilot evidence fields")
        name = record["company"]
        if not isinstance(name, str) or name not in names or name in records or identity(record) != identity(by_name[name]):
            raise ValueError("Duplicate or mismatched pilot identity")
        ident = record["identity_review"]
        if ident is not None:
            if not isinstance(ident, dict) or set(ident) != {"reference", "reviewed_on", "review_by"}:
                raise ValueError("Invalid identity review")
            ref = safe_url(ident["reference"])
            if not ref or ref.netloc in {h for hosts in HOSTS.values() for h in hosts} | {
                    urlsplit(url).netloc for url in API.values()}:
                raise ValueError("Identity review needs an independent public employer reference")
            review_dates(dict(ident, basis="published_terms"))
        permission = record["collection_review"]
        if permission is not None:
            if not isinstance(permission, dict) or permission.get("scope") != SCOPE:
                raise ValueError("Collection authorization must explicitly cover aggregate dry runs")
            review_dates({k: v for k, v in permission.items() if k != "scope"})
        records[name] = record
    return [by_name[n] for n in names], records


def state(review, today, identity_review=False):
    if review is None:
        return "missing"
    normalized = dict(review, basis="published_terms") if identity_review else {
        k: v for k, v in review.items() if k != "scope"}
    start, end = review_dates(normalized)
    return "future" if today < start else "expired" if today > end else "current"


def inspect_payload(data, candidate, today):
    if not isinstance(data, dict) or not isinstance(data.get("jobs"), list):
        raise ValueError("Invalid board payload")
    jobs = data["jobs"]
    source = candidate["source"]
    board = prefix_board(source, candidate["listing_prefix"])
    counts = Counter()
    seen = set()
    for row in jobs[:SAMPLE_CAP]:
        counts["sampled"] += 1
        if not isinstance(row, dict):
            counts["malformed"] += 1
            continue
        if source == "ashby" and row.get("isListed") is False:
            counts["hidden"] += 1
            continue
        raw_id = row.get("id")
        job_id = str(raw_id) if type(raw_id) in (str, int) else ""
        url = row.get("absolute_url" if source == "greenhouse" else "jobUrl")
        normalized = listing_url({"job_key": f"{source}:{board}:{job_id}", "job_url": url})
        link_ok = bool(normalized and normalized.startswith(candidate["listing_prefix"]))
        if not link_ok:
            counts["invalid_native_link"] += 1
        duplicate = bool(job_id and job_id in seen)
        if job_id:
            seen.add(job_id)
        if duplicate:
            counts["duplicate_id"] += 1
        loc = row.get("location")
        if source == "greenhouse":
            loc = loc.get("name") if isinstance(loc, dict) else None
        fields_ok = bool(clean(row.get("title"), 180) and clean(loc, 600))
        if not fields_ok:
            counts["missing_or_invalid_fields"] += 1
        # Never use update, discovery, or Ashby publish timestamps as original-date proof.
        posted = exact(row.get("first_published"), today) if source == "greenhouse" else ""
        if not posted:
            counts["original_date_unestablished"] += 1
        elif (today - date.fromisoformat(posted)).days >= 30:
            counts["original_date_stale"] += 1
        else:
            counts["recent_original_date_field"] += 1
            if link_ok and fields_ok and not duplicate:
                counts["sample_shape_and_date_pass"] += 1
    return {"payload_entries": len(jobs), "sample_truncated": len(jobs) > SAMPLE_CAP,
            "counts": dict(counts)}


def http_get(url, **kwargs):
    # Fresh unauthenticated session per request: no netrc, proxy credentials or cookies.
    import requests
    with requests.Session() as session:
        session.trust_env = False
        with session.get(url, **kwargs) as response:
            cap = ROBOTS_CAP if url.endswith("/robots.txt") else BODY_CAP
            start = time.monotonic()
            body = bytearray()
            if response.status_code == 200:
                for chunk in response.iter_content(8192):
                    if len(body) + len(chunk) > cap or time.monotonic() - start > 15:
                        raise ValueError("Response limit")
                    body.extend(chunk)
            return response.status_code, bytes(body)


class Probe:
    def __init__(self, get=http_get, pause=time.sleep):
        self.get, self.pause = get, pause
        self.http_count = 0
        self.robots = {}
        self.blocked = set()

    def request(self, url):
        if self.http_count >= HTTP_CAP:
            raise ValueError("Request limit")
        self.http_count += 1
        self.pause(INTERVAL)
        status, body = self.get(url, headers={"User-Agent": AGENT, "Accept": "*/*"},
                                timeout=(4, 5), allow_redirects=False, stream=True)
        cap = ROBOTS_CAP if url.endswith("/robots.txt") else BODY_CAP
        if len(body) > cap:
            raise ValueError("Response limit")
        return status, body

    def collect(self, candidate, today):
        token = prefix_board(candidate["source"], candidate["listing_prefix"])
        if not token or candidate["source"] not in API:
            return "unsupported", None
        url = API[candidate["source"]].format(token)
        host = urlsplit(url).netloc
        if host in self.blocked:
            return "host_deferred", None
        try:
            if host not in self.robots:
                status, body = self.request(f"https://{host}/robots.txt")
                if status not in (200, 404, 410):
                    self.blocked.add(host)
                    return "robots_unavailable", None
                parser = RobotFileParser()
                robots_text = body.decode("utf-8-sig") if status == 200 else ""
                if robots_text.lstrip().startswith("<"):
                    self.blocked.add(host)
                    return "robots_unavailable", None
                parser.parse(robots_text.splitlines())
                rate = parser.request_rate(AGENT)
                if (parser.crawl_delay(AGENT) or 0) > INTERVAL or (rate and rate.seconds > INTERVAL * rate.requests):
                    self.blocked.add(host)
                    return "robots_rate_limited", None
                self.robots[host] = parser
            if not self.robots[host].can_fetch(AGENT, url):
                return "robots_disallowed", None
            status, body = self.request(url)
            if status in (401, 403, 429) or status >= 500:
                self.blocked.add(host)
                return "access_deferred", None
            if status != 200:
                return "non_success_http", None
            return "sample_inspected", inspect_payload(json.loads(body), candidate, today)
        except (OSError, ValueError, TypeError, RecursionError):
            self.blocked.add(host)
            return "response_or_connection_failure", None


def report(pilot, records, approvals, today, batch, live=False, probe=None):
    selected = select_batch(pilot, batch)
    probe = probe or Probe()
    rows = []
    for candidate in pilot:
        name = candidate["company"]
        record = records.get(name, {})
        ident = state(record.get("identity_review"), today, True)
        collection = state(record.get("collection_review"), today)
        redistribution = review_state(candidate, approvals, today)
        conflict = redistribution in ("Board conflict — investigate", "Catalog identity mismatch — investigate")
        eligible = ident == collection == "current" and not conflict
        outcome, sample = "not_selected", None
        if candidate in selected:
            outcome = "withheld_evidence" if not eligible else "offline"
            if eligible and live:
                outcome, sample = probe.collect(candidate, today)
        blockers = ["private_registry_and_complete_collection_not_checked", "production_job_gates_not_checked"]
        if ident != "current":
            blockers.append("identity_evidence_" + ident)
        if collection != "current":
            blockers.append("collection_evidence_" + collection)
        if not redistribution.startswith("Current"):
            blockers.append("current_matching_redistribution_review_missing")
        rows.append({"company": name, "source": candidate["source"],
                     "identity_review": ident, "collection_review": collection,
                     "redistribution_review": redistribution, "collection_eligible": eligible,
                     "dry_run": outcome, "sample": sample,
                     "publication_readiness": "not_established", "publication_blockers": blockers})
    return {"schema_version": 1, "as_of_utc": today.isoformat(), "batch": batch,
            "live_requested": live, "http_requests": probe.http_count,
            "registry_and_complete_collection_verified": False,
            "publish_ready_verified": 0, "employers": rows}


def markdown(result):
    rows = result["employers"]
    lines = ["## Public employer verification pilot", "",
             f"UTC date: {result['as_of_utc']}; batch {result['batch']}; live requested: {result['live_requested']}.",
             f"Candidates: {len(rows)}; collection eligible by recorded evidence: "
             f"{sum(r['collection_eligible'] for r in rows)}; HTTP requests: {result['http_requests']}; "
             "publication-ready verified: **0**.", "",
             "| Employer | Identity | Collection | Redistribution review | Dry run | Payload / sampled |",
             "| --- | --- | --- | --- | --- | --- |"]
    for row in rows:
        sample = row["sample"]
        counts = f"{sample['payload_entries']} / {sample['counts'].get('sampled', 0)}" if sample else "—"
        lines.append("| " + " | ".join(safe_cell(str(v)) for v in (
            row["company"], row["identity_review"], row["collection_review"],
            row["redistribution_review"], row["dry_run"], counts)) + " |")
    lines += ["", "Recorded reviews are operator attestations, not independently verified permissions. "
              "A sampled response is not proof of vacancies, freshness, visa sponsorship or a complete collection. "
              "Private registry and audit evidence were not read. No source was approved, enabled or published. "
              "Existing production gates remain mandatory.", "",
              "The JSON artifact contains aggregate quality counters only; no listings or evidence references."]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=int, default=1)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--report", type=Path, required=True, help="New aggregate JSON report file")
    args = parser.parse_args()
    try:
        today = datetime.now(timezone.utc).date()
        pilot, records = load_pilot(json.loads(CONFIG.read_text(encoding="utf-8")), candidate_inventory())
        approvals = load_sources(json.loads(APPROVALS.read_text(encoding="utf-8")), allow_empty=True)
        if args.report.resolve() in {APPROVALS.resolve(), CONFIG.resolve(), OUTPUT.resolve()}:
            raise ValueError("Refusing a protected output path")
        select_batch(pilot, args.batch)
        # Reserve the new output before any requests; refuse overwrites, including production files.
        with args.report.open("x", encoding="utf-8") as output:
            result = report(pilot, records, approvals, today, args.batch, args.live)
            json.dump(result, output, indent=2, ensure_ascii=True)
            output.write("\n")
        summary = markdown(result)
        if path := os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(path, "a", encoding="utf-8") as output:
                output.write(summary)
        print(summary, flush=True)
    except (OSError, ValueError, TypeError, KeyError):
        parser.exit(1, "Pilot failed: check evidence schema, candidate identity, batch and new output path.\n")


if __name__ == "__main__":
    main()
