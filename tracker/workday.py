"""Bounded, read-only Workday career site search. Not a complete board census."""
import re
import time
from urllib.parse import urlsplit
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
import requests
from .adapters import Job, clean_html, _session
from .matcher import find_salary
from .posting_dates import workday_date

HOST = re.compile(r"([a-z0-9-]+)\.wd\d+\.myworkdayjobs\.com", re.I)
SITE = re.compile(r"[A-Za-z0-9_-]+")
SEARCHES = ("software engineer", "software developer", "frontend engineer", "backend engineer", "full stack engineer")
PILOT = {
    "Walmart": "https://walmart.wd504.myworkdayjobs.com/en-US/WalmartExternal",
    "Target": "https://target.wd5.myworkdayjobs.com/en-US/targetcareers",
    "Nordstrom": "https://nordstrom.wd501.myworkdayjobs.com/en-US/nordstrom_careers",
    "CVS Health": "https://cvshealth.wd1.myworkdayjobs.com/en-US/CVS_Health_Careers",
}

def parse_board(url):
    p = urlsplit(url)
    m = HOST.fullmatch(p.netloc)
    if p.scheme != "https" or not m:
        raise ValueError("Not a supported Workday career host")
    parts = p.path.strip("/").split("/")
    if parts and re.fullmatch(r"[a-z]{2}-[A-Z]{2}", parts[0]):
        parts.pop(0)
    if not parts or not SITE.fullmatch(parts[0]):
        raise ValueError("Missing Workday site")
    return p.netloc.lower(), m.group(1).lower(), parts[0]

def token_for(url):
    host, _, site = parse_board(url)
    return f"https://{host}/{site}"

def request_json(method, url, **kwargs):
    # Independent client: avoid hidden retries from the shared ATS transport.
    # Never bypass access restrictions or rotate identities.
    for attempt in range(2):
        time.sleep(2)
        response = requests.request(method, url, timeout=25, allow_redirects=False,
                                    headers={"User-Agent": "job-tracker/1.0", "Accept": "application/json"}, **kwargs)
        if response.status_code == 200:
            return response.json()
        if response.status_code != 429 or attempt:
            raise ValueError(f"Workday HTTP {response.status_code}")
        header = response.headers.get("Retry-After", "")
        try:
            delay = float(header)
        except ValueError:
            try:
                delay = (parsedate_to_datetime(header) - datetime.now(timezone.utc)).total_seconds()
            except (ValueError, TypeError, OverflowError):
                delay = 60
        if delay > 120:
            raise ValueError("Workday HTTP 429; server requests longer cooldown, deferred")
        print("Workday rate limited; honoring cooldown before one retry", flush=True)
        time.sleep(max(60, delay))
    raise ValueError("Workday HTTP 429")

def fetch(token, company, request=request_json):
    host, tenant, site = parse_board(token)
    root = f"https://{host}"
    base = f"{root}/wday/cxs/{tenant}/{site}"
    found = {}
    for search in SEARCHES[:2]:
        offset, total = 0, None
        query_paths = set()
        while offset < 60:
            payload = {"appliedFacets": {}, "limit": 20, "offset": offset, "searchText": search}
            data = request("POST", base + "/jobs", json=payload)
            entries = data["jobPostings"]
            if total is None:
                total = int(data["total"])
            if not entries:
                if offset < min(total,60):
                    raise ValueError("Workday incomplete pagination")
                break
            for entry in entries:
                path = entry["externalPath"]
                if not path.startswith("/job/") or "?" in path or "#" in path or ".." in path:
                    raise ValueError("Unexpected Workday detail path")
                if path in query_paths:
                    raise ValueError("Workday repeated listing within search; incomplete pagination")
                query_paths.add(path)
                found.setdefault(path, entry)
            offset += len(entries)
            if offset >= total:
                break
        if total is not None and total > 60:
            print(f"{company}: search {search!r} capped at 60; partial coverage")
    from .chewy import EXCLUDE
    jobs = {}
    detail_count = 0
    print(f"{company}: {len(found)} unique search results", flush=True)
    for path, entry in found.items():
        title = entry.get("title","")
        if EXCLUDE.search(title) or not re.search(r"\b(?:software|front[- ]?end|back[- ]?end|full[- ]?stack|web|application|ui|api|sde|swe)\b",title,re.I):
            continue
        if detail_count >= 20:
            print(f"{company}: detail cap reached; partial coverage")
            break
        detail_count += 1
        info = request("GET", base + path)["jobPostingInfo"]
        if info.get("canApply") is False:
            continue
        desc = clean_html(info.get("jobDescription"))
        jid = str(info.get("jobReqId") or "")
        if not desc or not jid:
            raise ValueError("Missing Workday requisition or description")
        location = info.get("location") or entry.get("locationsText") or ""
        country = ((info.get("jobRequisitionLocation") or {}).get("country") or {}).get("alpha2Code","")
        if country and country.upper() != "US":
            continue
        if country.upper() == "US":
            location += ", United States"
        posted = workday_date(info,entry)
        remote = "remote" in (str(info.get("remoteType",""))+" "+location).lower()
        jobs[jid] = Job("workday", token_for(token), company, jid, info.get("title") or title,
                        location, "", find_salary(desc), posted, root+"/"+site+path, desc, remote, info.get("timeType") or entry.get("timeType"))
    print(f"{company}: {detail_count} detail requests, {len(jobs)} eligible complete postings", flush=True)
    return list(jobs.values())

def onboard(ws, existing, fetcher=fetch):
    names = {c["company"].casefold() for c in existing}
    tokens = {c["board_token"].casefold() for c in existing}
    ready, results = [], {}
    for company, url in PILOT.items():
        token = token_for(url)
        if company.casefold() in names or token.casefold() in tokens:
            continue
        try:
            jobs = fetcher(token, company)
            if not jobs:
                raise ValueError("No complete engineering postings")
        except Exception as exc:
            print(f"Workday pilot {company}: not enabled ({type(exc).__name__}: {exc})")
            continue
        ready.append([company,url,"workday",token,"TRUE"])
        results[company] = jobs
        print(f"Workday pilot {company}: validated {len(jobs)} postings")
    if ready:
        ws.append_rows(ready,value_input_option="RAW")
    return results
