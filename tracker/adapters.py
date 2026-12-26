"""ATS adapters: each returns a list of Job with the full job description text."""
import html
import re
from dataclasses import dataclass
from datetime import datetime, timezone

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .matcher import find_salary
from .posting_dates import exact, indexed
from .board_integrity import parse_board
from .source_health import request_json, guard_batch

_session = requests.Session()
_session.headers["User-Agent"] = "job-tracker/1.0 (personal job search automation)"
_session.mount("https://", HTTPAdapter(max_retries=Retry(
    total=3, backoff_factor=1.5, status_forcelist=[429, 500, 502, 503, 504])))

ATS_PATTERNS = [
    ("greenhouse", r"greenhouse\.io/embed/job_board(?:/js)?\?for=([\w-]+)"),
    ("greenhouse", r"boards-api\.greenhouse\.io/v1/boards/([\w-]+)"),
    ("greenhouse", r"(?:boards|job-boards)\.greenhouse\.io/(?!embed)([\w-]+)"),
    ("ashby",      r"jobs\.ashbyhq\.com/([\w.%-]+)"),
    ("lever",      r"jobs\.lever\.co/([\w-]+)"),
    ("smartrecruiters", r"jobs\.smartrecruiters\.com/([\w-]+)"),
]


@dataclass
class Job:
    ats: str
    token: str
    company: str
    id: str
    title: str
    location: str
    department: str
    salary: str
    posted: str
    url: str
    description: str
    remote: bool
    employment_type: object = None

    @property
    def key(self) -> str:
        return f"{self.ats}:{self.token}:{self.id}"


def detect_ats(careers_url: str):
    """Return (ats_type, board_token) from a careers URL, or ('', '') if unknown."""
    from .workday import token_for
    try:
        return "workday", token_for(careers_url or "")
    except ValueError:
        pass
    for ats, pat in ATS_PATTERNS:
        m = re.search(pat, careers_url or "")
        if m:
            return ats, m.group(1)
    return "", ""


def clean_html(raw: str) -> str:
    text = html.unescape(raw or "")            # Greenhouse returns HTML-escaped HTML
    text = re.sub(r"<(?:br|/p|/li|/h\d)[^>]*>", "\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    return re.sub(r"[ \t\r\f\v]+", " ", text).strip()


def _get_json(url, **params):
    return request_json(_session, url, params)


def _date(value) -> str:
    if not value:
        return ""
    if isinstance(value, (int, float)):        # epoch milliseconds (Lever)
        return datetime.fromtimestamp(value / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
    return str(value)[:10]


def fetch_greenhouse(token, company):
    data = _get_json(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs", content="true")
    if not isinstance(data, dict) or "jobs" not in data:
        raise ValueError("Unexpected Greenhouse board envelope")
    meta = data.get("meta")
    issues = {"malformed_metadata": 1} if meta is not None and not isinstance(meta, dict) else {}
    total = meta.get("total") if isinstance(meta, dict) else None

    def parse(j):
        desc = clean_html(j.get("content"))
        loc = (j.get("location") or {}).get("name", "") or ""
        dept = ", ".join(d.get("name", "") for d in j.get("departments", []) or [])
        return Job("greenhouse", token, company, str(j["id"]), j.get("title", ""), loc, dept,
                   find_salary(desc), exact(j.get("first_published")) or indexed([{"content": desc}]),
                   j.get("absolute_url", ""), desc, "remote" in loc.lower())

    return guard_batch(parse_board(data["jobs"], parse, reported_total=total, issues=issues), "greenhouse", token)


def fetch_ashby(token, company):
    data = _get_json(f"https://api.ashbyhq.com/posting-api/job-board/{token}", includeCompensation="true")
    if not isinstance(data, dict) or "jobs" not in data:
        raise ValueError("Unexpected Ashby board envelope")

    def parse(j):
        desc = j.get("descriptionPlain") or clean_html(j.get("descriptionHtml"))
        comp = (j.get("compensation") or {}).get("compensationTierSummary", "") or find_salary(desc)
        loc = j.get("location", "") or ""
        return Job("ashby", token, company, str(j["id"]), j.get("title", ""), loc,
                   j.get("department", "") or "", comp, _date(j.get("publishedAt")),
                   j.get("jobUrl", ""), desc, bool(j.get("isRemote")) or "remote" in loc.lower(), j.get("employmentType"))

    return guard_batch(parse_board(data["jobs"], parse, hidden=lambda j: j.get("isListed") is False), "ashby", token)


def fetch_lever(token, company):
    data = _get_json(f"https://api.lever.co/v0/postings/{token}", mode="json")

    def parse(j):
        parts = [j.get("descriptionPlain", "")]
        for lst in j.get("lists", []) or []:       # requirements / responsibilities live here
            parts.append(lst.get("text", ""))
            parts.append(clean_html(lst.get("content")))
        parts.append(j.get("additionalPlain", ""))
        desc = "\n".join(p for p in parts if p)
        cat = j.get("categories") or {}
        loc = cat.get("location", "") or ""
        return Job("lever", token, company, str(j["id"]), j.get("text", ""), loc,
                   cat.get("team", "") or "", find_salary(desc), _date(j.get("createdAt")),
                   j.get("hostedUrl", ""), desc,
                   j.get("workplaceType") == "remote" or "remote" in loc.lower(), cat.get("commitment"))

    return guard_batch(parse_board(data, parse), "lever", token)


def fetch_smartrecruiters(token, company):
    base = f"https://api.smartrecruiters.com/v1/companies/{token}/postings"
    jobs, offset = [], 0
    seen = set()
    while True:
        data = _get_json(base, limit=100, offset=offset)
        entries = data["content"]
        total = int(data["totalFound"])
        for j in entries:
            jid = str(j["id"])
            if jid in seen:
                raise ValueError("Repeated SmartRecruiters listing; incomplete pagination")
            seen.add(jid)
            loc = j.get("location") or {}
            if str(loc.get("country", "")).upper() != "US":
                continue
            detail = _get_json(base + "/" + str(j["id"]))
            sections = (detail.get("jobAd") or {}).get("sections") or {}
            desc = "\n".join(clean_html(v.get("text", "")) for v in sections.values() if isinstance(v, dict))
            if not desc:
                raise ValueError("Missing SmartRecruiters description")
            location = ", ".join(str(loc[k]) for k in ("city","region","country") if loc.get(k))
            jobs.append(Job("smartrecruiters", token, company, str(j["id"]), j.get("name",""), location, "",
                            find_salary(desc), _date(j.get("releasedDate")),
                            f"https://jobs.smartrecruiters.com/{token}/{j['id']}", desc, bool(loc.get("remote")), detail.get("typeOfEmployment") or j.get("typeOfEmployment")))
        offset += len(entries)
        if offset >= total:
            break
        if not entries or offset > 10000:
            raise ValueError("Incomplete SmartRecruiters pagination")
    return jobs


def fetch_workday(token, company):
    from .workday import fetch
    return fetch(token, company)


ADAPTERS = {"workday": fetch_workday, "greenhouse": fetch_greenhouse, "ashby": fetch_ashby, "lever": fetch_lever, "smartrecruiters": fetch_smartrecruiters}


def fetch_jobs(ats, token, company):
    if ats not in ADAPTERS:
        raise ValueError(f"unsupported ATS '{ats}'")
    return ADAPTERS[ats](token, company)

