"""Bounded, read-only Coursera replacement-source diagnostic.

This is not an adapter, publication approval, or proof of complete coverage.
No credentials, cookies, Sheets, database, redirects, or discovery APIs.
"""
import argparse
from collections import Counter
from datetime import date
from html.parser import HTMLParser
import json
import os
import re
from urllib.error import HTTPError
from urllib.parse import urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from urllib.robotparser import RobotFileParser

ORIGIN = "https://careers.coursera.com"
ROBOTS = ORIGIN + "/robots.txt"
SEARCH_PAGES = (ORIGIN + "/jobs/search/careers", ORIGIN + "/jobs/search")
AGENT = "job-tracker"
MAX_DETAILS = 4
MAX_BYTES = 1024 * 1024
TIMEOUT = 12
JOB_PATH = re.compile(r"/jobs/[a-z0-9][a-z0-9-]{1,240}/?", re.I)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def detail_url(href, base):
    """Reject external hosts, credentials, ports, search paths and fragments."""
    try:
        url = urlsplit(urljoin(base, href))
    except ValueError:
        return None
    if (url.scheme != "https" or url.netloc != "careers.coursera.com"
            or not JOB_PATH.fullmatch(url.path) or url.fragment
            or url.path.rstrip("/").casefold() in {"/jobs/search", "/jobs/homepage", "/jobs/apply"}):
        return None
    return ORIGIN + url.path.rstrip("/")


def get_text(url):
    """At most one bounded request. Never follow redirects."""
    if url not in (ROBOTS, *SEARCH_PAGES) and detail_url(url, ORIGIN) != url:
        raise ValueError("URL outside reviewed source")
    req = Request(url, headers={"User-Agent": AGENT + "/1.0", "Accept": "text/html,text/plain"})
    try:
        with build_opener(NoRedirect()).open(req, timeout=TIMEOUT) as response:
            content_type = response.headers.get_content_type()
            body = response.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise ValueError("Response exceeds byte limit")
            return response.status, content_type, body.decode("utf-8", errors="replace")
    except HTTPError as exc:
        return exc.code, "", ""


class Page(HTMLParser):
    def __init__(self, html, base):
        super().__init__(convert_charrefs=True)
        self.links = set()
        self.blocks = []
        self.script = None
        self.base = base
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and isinstance(attrs.get("href"), str):
            if url := detail_url(attrs["href"], self.base):
                self.links.add(url)
        if tag == "script" and (attrs.get("type") or "").casefold() == "application/ld+json":
            self.script = []

    def handle_data(self, data):
        if self.script is not None:
            self.script.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.script is not None:
            self.blocks.append("".join(self.script))
            self.script = None


def postings(value):
    """Walk structured data only, with bounded depth."""
    pending = [(value, 0)]
    while pending:
        obj, depth = pending.pop()
        if depth > 30:
            continue
        if isinstance(obj, list):
            pending.extend((v, depth + 1) for v in obj)
        elif isinstance(obj, dict):
            kind = obj.get("@type")
            if kind == "JobPosting" or isinstance(kind, list) and "JobPosting" in kind:
                yield obj
            pending.extend((v, depth + 1) for v in obj.values() if isinstance(v, (list, dict)))


def sample_status(page, url, today):
    found = []
    for block in page.blocks:
        try:
            found.extend(postings(json.loads(block)))
        except (ValueError, RecursionError):
            return "Invalid structured data"
    if len(found) != 1:
        return "No unique JobPosting"
    item = found[0]
    org = item.get("hiringOrganization")
    org = org.get("name") if isinstance(org, dict) else None
    if not isinstance(org, str) or org.strip().casefold() not in {"coursera", "coursera, inc.", "coursera inc.", "coursera + udemy"}:
        return "Employer identity unconfirmed"
    ident = item.get("identifier")
    ident = ident.get("value") if isinstance(ident, dict) else ident
    if not isinstance(ident, (str, int)) or isinstance(ident, bool) or not str(ident).strip():
        return "Requisition identity missing"
    if any(not isinstance(item.get(k), str) or not item[k].strip() for k in ("title", "description")):
        return "Required fields missing"
    target = item.get("url")
    if target is not None and (not isinstance(target, str) or detail_url(target, url) != url):
        return "Listing URL mismatch"
    expiry = item.get("validThrough")
    if expiry:
        try:
            if date.fromisoformat(str(expiry)[:10]) < today:
                return "Expired structured posting"
        except ValueError:
            return "Invalid expiration date"
    return "Structured sample only"


def run_probe(fetch=get_text, today=None):
    today = today or date.today()
    results = Counter()
    links = set()
    summary = {"requests": 0, "search_pages": 0, "candidate_links": 0, "details_sampled": 0,
               "outcomes": results, "state": "blocked"}

    def read(url):
        summary["requests"] += 1
        try:
            return fetch(url)
        except Exception:
            return 0, "", ""

    status, kind, body = read(ROBOTS)
    if status != 200 or kind != "text/plain" or not re.search(r"(?im)^\s*user-agent\s*:\s*[^\s#]+", body):
        results["Robots policy unverified"] += 1
        return summary
    policy = RobotFileParser()
    policy.parse(body.splitlines())
    # Deny conservatively even if a more permissive group/rule appears first.
    # The stdlib parser does not implement all wildcard/longest-match semantics.
    deny = [line.split("#", 1)[0].strip() for line in re.findall(r"(?im)^[ \t]*disallow[ \t]*:[ \t]*([^\r\n]*)", body)]
    if any("*" in rule or "$" in rule or "%" in rule for rule in deny):
        results["Robots syntax requires manual review"] += 1
        return summary

    def permitted(url):
        path = urlsplit(url).path
        return policy.can_fetch(AGENT, url) and not any(rule and path.startswith(rule) for rule in deny)
    # Respect any declared crawl delay / request rate conservatively: this
    # short diagnostic never overrides a site's traffic policy.
    if policy.crawl_delay(AGENT) or policy.request_rate(AGENT):
        results["Robots traffic limit requires manual review"] += 1
        return summary

    for url in SEARCH_PAGES:
        if not permitted(url):
            results["Search path disallowed"] += 1
            continue
        status, kind, body = read(url)
        if status != 200 or kind != "text/html":
            results["Search response unavailable"] += 1
            continue
        summary["search_pages"] += 1
        links.update(Page(body, url).links)
    summary["candidate_links"] = len(links)
    if not links:
        results["No direct detail links; coverage unconfirmed"] += 1
        return summary
    for url in sorted(links)[:MAX_DETAILS]:
        if not permitted(url):
            results["Detail path disallowed"] += 1
            continue
        status, kind, body = read(url)
        summary["details_sampled"] += 1
        if status != 200 or kind != "text/html":
            results["Detail response unavailable"] += 1
            continue
        results[sample_status(Page(body, url), url, today)] += 1
    if results["Structured sample only"] and sum(results.values()) == results["Structured sample only"] and summary["search_pages"] == len(SEARCH_PAGES):
        summary["state"] = "sample evidence only"
    return summary


def render(summary):
    lines = ["## Coursera source recovery (read-only)", "",
             "| Metric | Result |", "| --- | --- |",
             f"| State | {summary['state']} |"]
    for key in ("requests", "search_pages", "candidate_links", "details_sampled"):
        lines.append(f"| {key.replace('_', ' ').capitalize()} | {summary[key]} |")
    for label, count in sorted(summary["outcomes"].items()):
        lines.append(f"| {label} | {count} |")
    lines += ["", "No complete coverage, permission, live vacancy, source activation or publication is established by this sample."]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Explicitly run the bounded read-only network probe")
    args = parser.parse_args()
    if not args.live:
        parser.error("explicit --live required")
    summary = run_probe()
    report = render(summary)
    print(report)
    if path := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as out:
            out.write(report)
    return 0 if summary["state"] == "sample evidence only" else 1


if __name__ == "__main__":
    raise SystemExit(main())
