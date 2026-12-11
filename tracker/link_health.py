"""Advisory link health checks for exact, native ATS requisition URLs."""
import os
import re
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit, parse_qsl
from urllib.robotparser import RobotFileParser

HEADERS = ["Job key", "Company", "Listing URL", "Checked UTC", "Outcome",
           "Consecutive missing", "Next check UTC"]
TAB = "Job Link Health"
AGENT = "job-tracker/1.0"
CAP = 12
HOST_CAP = 3
MAX_HTTP = 18
HOSTS = {
    "greenhouse": {"boards.greenhouse.io", "job-boards.greenhouse.io"},
    "lever": {"jobs.lever.co", "jobs.eu.lever.co"},
    "ashby": {"jobs.ashbyhq.com"},
    "smartrecruiters": {"jobs.smartrecruiters.com"},
}
TRACKING = {"gh_src", "source", "utm_source", "utm_medium", "utm_campaign",
            "utm_content", "utm_term"}
MIN_TIME = datetime.min.replace(tzinfo=timezone.utc)


def listing_url(row):
    """Only probe native ATS paths whose board and requisition match the key."""
    try:
        ats, board, job_id = row.get("job_key", "").split(":")
        raw = row.get("job_url", "")
        if not isinstance(raw, str) or re.search(r"[\s\\\x00-\x1f\x7f]", raw):
            return ""
        p = urlsplit(raw)
        if p.scheme != "https" or p.netloc not in HOSTS.get(ats, set()) or p.fragment:
            return ""
        if not re.fullmatch(r"[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*", board):
            return ""
        if not re.fullmatch(r"[A-Za-z0-9_-]+", job_id):
            return ""
        expected = f"/{board}/jobs/{job_id}" if ats == "greenhouse" else f"/{board}/{job_id}"
        if p.path not in (expected, expected + "/"):
            return ""
        if any(k not in TRACKING for k, _ in parse_qsl(p.query, keep_blank_values=True, strict_parsing=True)):
            return ""
        # Tracking parameters are irrelevant to the requisition and never transmitted.
        return f"https://{p.netloc}{p.path}"
    except (AttributeError, TypeError, ValueError):
        return ""


def timestamp(value):
    try:
        parsed = datetime.fromisoformat(value)
        return parsed.astimezone(timezone.utc) if parsed.tzinfo else MIN_TIME
    except (TypeError, ValueError):
        return MIN_TIME


def due_jobs(candidates, state, now):
    def due(item):
        key, (_, url) = item
        old = state.get(key)
        return timestamp(old[6]) if old and old[2] == url else MIN_TIME
    jobs = sorted((item for item in candidates.items() if due(item) <= now),
                  key=lambda item: (due(item), item[0]))
    # Reserve a small part of each run for rechecking initial missing evidence,
    # without letting a large missing backlog starve the normal rotation.
    rechecks = [item for item in jobs if item[0] in state
                and state[item[0]][4] == "Missing HTTP 404/410"
                and state[item[0]][2] == item[1][1]][:3]
    keys = {item[0] for item in rechecks}
    return rechecks + [item for item in jobs if item[0] not in keys]


def record(key, company, url, outcome, previous, now):
    missing = 0
    if outcome == "Missing HTTP 404/410":
        missing = 1
        if previous and previous[2] == url and previous[4] in ("Missing HTTP 404/410", "Review repeated missing"):
            try:
                old_count = max(1, min(2, int(previous[5])))
            except (TypeError, ValueError):
                old_count = 1
            checked = timestamp(previous[3])
            if checked != MIN_TIME:
                missing = min(2, old_count + int(now - checked >= timedelta(hours=6)))
        if missing >= 2:
            outcome = "Review repeated missing"
    delay = timedelta(days=7) if outcome == "Reachable (not vacancy proof)" else timedelta(hours=24)
    if missing == 1:
        delay = timedelta(hours=6)
    return [key, company, url, now.isoformat(), outcome, missing, (now + delay).isoformat()]


class Auditor:
    def __init__(self, get, pause=time.sleep):
        self.get = get
        self.pause = pause
        self.http_count = 0
        self.host_counts = Counter()
        self.robots = {}
        self.blocked = set()

    def request(self, url, robots=False):
        self.http_count += 1
        self.pause(1)
        # No redirects, cookies or authenticated requests; read only small robots files.
        with self.get(url, headers={"User-Agent": AGENT}, timeout=(4, 5),
                      allow_redirects=False, stream=True) as response:
            body = b""
            if robots and response.status_code == 200:
                for chunk in response.iter_content(8192):
                    body += chunk
                    if len(body) > 128_000:
                        return 503, ""
            return response.status_code, body.decode("utf-8", errors="replace")

    def check(self, url):
        host = urlsplit(url).netloc
        if host in self.blocked or self.host_counts[host] >= HOST_CAP:
            return None
        needed = 1 + int(host not in self.robots)
        if self.http_count + needed > MAX_HTTP:
            return None
        try:
            if host not in self.robots:
                status, body = self.request(f"https://{host}/robots.txt", robots=True)
                if status not in (200, 404, 410):
                    self.blocked.add(host)
                    return "Robots unavailable"
                parser = RobotFileParser()
                parser.parse(body.splitlines())
                rate = parser.request_rate(AGENT)
                delay = parser.crawl_delay(AGENT) or 0
                if delay > 1 or (rate and rate.seconds > rate.requests):
                    self.blocked.add(host)
                    return "Robots rate limited"
                self.robots[host] = parser
            if not self.robots[host].can_fetch(AGENT, url):
                self.host_counts[host] += 1
                return "Robots disallowed"
            self.host_counts[host] += 1
            status, _ = self.request(url)
        except OSError:
            self.blocked.add(host)
            return "Temporary connection failure"
        if status == 200:
            return "Reachable (not vacancy proof)"
        if status in (404, 410):
            return "Missing HTTP 404/410"
        if 300 <= status < 400:
            return "Redirect review"
        if status in (401, 403, 429) or status >= 500:
            self.blocked.add(host)
            return "Access temporarily deferred"
        return "Other HTTP response"


def audit(candidates, previous, now, auditor):
    # Keep history only for current exact URL identities. Never mutate source rows.
    state = {key: old for key, old in previous.items()
             if key in candidates and old[2] == candidates[key][1]}
    due = due_jobs(candidates, state, now)
    checked = 0
    for key, (company, url) in due:
        if checked >= CAP:
            break
        outcome = auditor.check(url)
        if outcome is None:
            continue
        state[key] = record(key, company, url, outcome, state.get(key), now)
        checked += 1
    counts = Counter(row[4] for row in state.values())
    return state, checked, len(due) - checked, counts


def summary(message):
    print(message, flush=True)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as handle:
            handle.write("\n### Employer job link health\n\n" + message + "\n")


def run():
    import requests
    from . import sheet
    from .posting_freshness import available

    sh = sheet.connect()
    now = datetime.now(timezone.utc)
    tabs = {w.title: w for w in sh.worksheets()}
    names = [c["company"] for c in sheet.read_companies(tabs["Companies"]) if c["enabled"]]
    candidates = {}
    unsupported = 0
    conflicting = set()
    for name, values in sheet.company_values(sh, tabs, names):
        for raw in values[1:]:
            row = dict(zip(values[0], raw))
            if row.get("company") != name or not available(row, now.date()):
                continue
            url = listing_url(row)
            if not url:
                unsupported += 1
                continue
            key = row["job_key"]
            if key in candidates and candidates[key] != (name, url):
                conflicting.add(key)
            candidates[key] = (name, url)
    for key in conflicting:
        candidates.pop(key, None)
    ws = sheet._get_or_create(sh, TAB, HEADERS)
    raw = ws.get_all_values()
    if not raw or raw[0] != HEADERS:
        raise ValueError("Link health report header mismatch")
    prior = {r[0]: r for r in raw[1:] if len(r) == len(HEADERS) and r[0]}
    auditor = Auditor(requests.get)
    state, checked, deferred, counts = audit(candidates, prior, now, auditor)
    if state != prior:
        sheet.refresh_view(sh, TAB, HEADERS, sorted(state.values(), key=lambda r: (r[4] != "Review repeated missing", r[1], r[0])))
    summary(f"Supported eligible listings: {len(candidates)}; checked this run: {checked}; "
            f"due but deferred: {deferred}; outside audit coverage: {unsupported + len(conflicting)}; "
            f"HTTP requests: {auditor.http_count}/{MAX_HTTP}; "
            f"latest recorded repeated missing: {counts['Review repeated missing']}. "
            "Advisory only; no job or application status changed.")


if __name__ == "__main__":
    try:
        run()
    except Exception as exc:
        # Ancillary checks must not block a successful collection or database publication.
        summary(f"::warning::Link health audit deferred ({type(exc).__name__}); existing job data unchanged.")
