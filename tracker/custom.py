"""Custom career pages (no recognised ATS).
Order of attack: embedded ATS in the page -> JobPosting JSON-LD on the page -> job links + sitemap
(each job page's JSON-LD). Respects robots.txt. JavaScript-only pages without JSON-LD can't be read."""
import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from urllib import robotparser
from urllib.parse import urljoin, urlparse

from . import config
from .adapters import Job, _session, clean_html, detect_ats
from .matcher import find_salary

LD = re.compile(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', re.I | re.S)
JOB_PATH = re.compile(r"/(?:jobs?|careers?|positions?|openings?|opportunit\w*|vacanc\w*|postings?|"
                      r"requisitions?|roles?)/[^/?#]+", re.I)
ASSET = re.compile(r"\.(?:pdf|png|jpe?g|gif|svg|css|js|ico|zip|xml|webp)(?:\?|$)", re.I)
_robots = {}


def _fetch_text(url):
    r = _session.get(url, timeout=25)
    r.raise_for_status()
    return r.text


def allowed(url):
    p = urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    if base not in _robots:
        rp = robotparser.RobotFileParser()
        try:
            r = _session.get(base + "/robots.txt", timeout=10)
            rp.parse(r.text.splitlines() if r.status_code == 200 else [])
        except Exception:
            rp.parse([])
        _robots[base] = rp
    return _robots[base].can_fetch("job-tracker", url)


def detect_embedded(html):
    """Many 'custom' pages just embed Greenhouse/Ashby/Lever. Returns (ats, token) or ('','')."""
    return detect_ats(html or "")


def _walk(o):
    if isinstance(o, list):
        for x in o:
            yield from _walk(x)
    elif isinstance(o, dict):
        t = o.get("@type")
        if t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t):
            yield o
        for v in o.values():
            if isinstance(v, (list, dict)):
                yield from _walk(v)


def parse_jsonld(html):
    out = []
    for block in LD.findall(html or ""):
        try:
            out += list(_walk(json.loads(block.strip())))
        except ValueError:
            continue
    return out


def _name(v):
    return (v.get("name") if isinstance(v, dict) else v) or ""


def _location(p):
    locs = p.get("jobLocation") or []
    parts = []
    for l in ([locs] if isinstance(locs, dict) else locs):
        a = l.get("address") if isinstance(l, dict) else None
        if isinstance(a, str):
            parts.append(a)
        elif isinstance(a, dict):
            parts.append(", ".join(x for x in (a.get("addressLocality"), a.get("addressRegion"),
                                               _name(a.get("addressCountry"))) if x))
    loc = "; ".join(x for x in parts if x)
    remote = p.get("jobLocationType") == "TELECOMMUTE"
    if remote:
        req = p.get("applicantLocationRequirements") or []
        countries = ", ".join(_name(r) for r in ([req] if isinstance(req, dict) else req) if _name(r))
        loc = loc or ("Remote, " + countries if countries else "Remote")
    return loc, remote


def _salary(p, desc):
    bs = p.get("baseSalary")
    if isinstance(bs, dict):
        v = bs.get("value") if isinstance(bs.get("value"), dict) else {}
        lo, hi = v.get("minValue"), v.get("maxValue")
        if lo or hi:
            sym = "$" if (bs.get("currency") or "USD") == "USD" else (bs.get("currency") or "") + " "
            amt = "-".join(f"{sym}{float(x):,.0f}" for x in (lo, hi) if x)
            return f"{amt}/{str(v.get('unitText', '')).lower()}".rstrip("/")
    return find_salary(desc)


def to_job(p, page_url, company):
    valid = str(p.get("validThrough") or "")[:10]
    if valid and valid < date.today().isoformat():
        return None                                              # expired posting
    title = (p.get("title") or "").strip()
    if not title:
        return None
    desc = clean_html(p.get("description") or "")
    loc, remote = _location(p)
    ident = p.get("identifier")
    jid = str(ident.get("value") if isinstance(ident, dict) else ident or "") \
        or hashlib.sha1((p.get("url") or page_url).encode()).hexdigest()[:12]
    host = urlparse(page_url).netloc
    return Job("custom", host, company, jid, title, loc, "", _salary(p, desc),
               str(p.get("datePosted") or "")[:10], p.get("url") or page_url, desc, remote)


def candidate_links(html, base):
    host = urlparse(base).netloc.split(":")[0]
    root = ".".join(host.split(".")[-2:])
    out = []
    for href in re.findall(r'href=["\']([^"\'#]+)', html or "", re.I):
        u = urljoin(base, href.strip())
        pu = urlparse(u)
        if pu.scheme in ("http", "https") and pu.netloc.split(":")[0].endswith(root) \
                and JOB_PATH.search(pu.path) and not ASSET.search(u) and u.rstrip("/") != base.rstrip("/"):
            out.append(u.split("#")[0])
    return list(dict.fromkeys(out))


def sitemap_job_urls(base):
    p = urlparse(base)
    root = f"{p.scheme}://{p.netloc}"
    maps = [root + "/sitemap.xml"]
    try:
        maps += re.findall(r"(?im)^sitemap:\s*(\S+)", _session.get(root + "/robots.txt", timeout=10).text)
    except Exception:
        pass
    urls, seen, queue = [], set(), list(dict.fromkeys(maps))[:6]
    while queue and len(seen) < 8:
        m = queue.pop(0)
        if m in seen:
            continue
        seen.add(m)
        try:
            xml = _fetch_text(m)
        except Exception:
            continue
        locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", xml)
        for u in locs:
            if u.endswith(".xml") or "sitemap" in u.lower():
                queue.append(u)
            elif JOB_PATH.search(urlparse(u).path):
                urls.append(u)
    return list(dict.fromkeys(urls))


def fetch_custom(careers_url, company, html=None):
    html = html if html is not None else _fetch_text(careers_url)
    found = parse_jsonld(html)
    jobs = [j for j in (to_job(p, careers_url, company) for p in found) if j]
    if not jobs:
        links = candidate_links(html, careers_url)
        if len(links) < 3:
            links += sitemap_job_urls(careers_url)
        links = [u for u in dict.fromkeys(links) if allowed(u)][:config.MAX_DETAIL_PAGES]

        def one(u):
            try:
                return [j for j in (to_job(p, u, company) for p in parse_jsonld(_fetch_text(u))) if j]
            except Exception:
                return []
        with ThreadPoolExecutor(max_workers=4) as pool:
            for res in pool.map(one, links):
                jobs += res
    jobs = list({j.key: j for j in jobs}.values())
    if not jobs:
        raise ValueError("no JobPosting data found (page is probably JavaScript-rendered; "
                         "Hiring Cafe may cover this company)")
    return jobs
