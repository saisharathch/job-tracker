"""Bounded discovery from Walmart's public career pages; no access-control bypass."""
import re
import time
from urllib.parse import urlsplit, urljoin, urlencode
from urllib.robotparser import RobotFileParser
import requests
from . import custom, chewy, workday, filters, posting_dates
from .adapters import clean_html

ROOT="https://careers.walmart.com"
USER_AGENT="job-tracker/1.0"
JOB_PATH=re.compile(r"/us/en/jobs/(R-\d+)/?$",re.I)
TERMS=("software engineer","software developer","frontend engineer","backend engineer","full stack engineer","application developer")
DETAIL_LIMIT=12
RENDER_LIMIT=4
RENDER_ATTEMPTS=0
RENDER_BLOCKED=False

def job_link(value,base=ROOT):
    p=urlsplit(urljoin(base,value))
    m=JOB_PATH.fullmatch(p.path)
    if p.scheme=="https" and p.netloc==urlsplit(ROOT).netloc and m:
        return ROOT+"/us/en/jobs/"+m.group(1).upper()
    return ""

def extract(html,url,token):
    link=job_link(url)
    if not link:
        return None
    jid=link.rsplit("/",1)[1]
    for item in custom.parse_jsonld(html):
        identifier=item.get("identifier")
        ident=str(identifier.get("value","") if isinstance(identifier,dict) else identifier or "")
        if ident and ident.upper()!=jid:
            continue
        job=custom.to_job(item,link,"Walmart")
        if job and job.description.strip() and not chewy.EXCLUDE.search(job.title):
            job.ats="workday" # preserve existing requisition key namespace
            job.token=workday.token_for(token)
            job.id=jid
            job.url=link
            return job
    return None

def rendered_post(url, title, role_text, apply_enabled):
    """Validate the actual job detail UI when Walmart publishes no JSON-LD."""
    link=job_link(url)
    if not link or not apply_enabled or not isinstance(role_text,str):
        return None
    jid=link.rsplit("/",1)[-1]
    title=title.strip()
    lines=[line.strip() for line in role_text.splitlines() if line.strip()]
    if not title or not lines or title != lines[0] or jid not in lines[:15]:
        return None
    if len(role_text)<400 or not re.search(r"what you.ll do|minimum qualifications",role_text,re.I):
        return None
    location_match=re.search(r"(?im)^\s*Primary Location\.{0,3}\s*\n\s*([^\n]+)",role_text)
    if not location_match:
        return None
    location=location_match[1].split(" Walmart and its subsidiaries")[0].strip()
    if not filters.confirmed_us(location) or filters.FOREIGN.search(location):
        return None
    # Only an explicit posting date on the detail page; never first seen or crawl time.
    posted=posting_dates.indexed([{"content":"\n".join(lines[:15])}])
    return {"@type":"JobPosting","identifier":{"value":jid},"url":link,
            "hiringOrganization":{"name":"Walmart"},"title":title,
            "description":role_text,"jobLocation":{"address":location},
            "datePosted":posted}

def rendered_page_post(page,expected):
    try:
        detail=page.locator("#RoleDetails")
        detail.wait_for(state="visible",timeout=8000)
        if job_link(page.url)!=expected:
            return None
        title=detail.locator("h1").inner_text(timeout=3000)
        role=detail.inner_text(timeout=3000)
        buttons=page.get_by_role("button",name="Apply now",exact=True)
        enabled=any(b.is_visible() and b.is_enabled() for b in buttons.all())
        return rendered_post(expected,title,role,enabled)
    except Exception:
        return None

def render_for_verification(url):
    """Bounded normal browser rendering after an allowed HTTP 200 response."""
    global RENDER_ATTEMPTS, RENDER_BLOCKED
    if RENDER_BLOCKED or RENDER_ATTEMPTS>=RENDER_LIMIT or job_link(url)!=url:
        return "Rendered check deferred",None
    RENDER_ATTEMPTS+=1
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            try:
                page=browser.new_page(user_agent=USER_AGENT)
                time.sleep(3)
                response=page.goto(url,wait_until="domcontentloaded",timeout=15000)
                if response and response.status in (401,403,429,503):
                    RENDER_BLOCKED=True
                    return "Rendered access deferred",None
                if not response or response.status!=200:
                    return "Rendered check unconfirmed",None
                if urlsplit(page.url).netloc!="careers.walmart.com":
                    return "Rendered check unconfirmed",None
                post=rendered_page_post(page,url)
                if urlsplit(page.url).netloc=="careers.walmart.com" and urlsplit(page.url).path.rstrip("/") == "/us/en/job-not-found":
                    return "Official listing unavailable",None
                return ("Rendered job verified",post) if post else ("Rendered check unconfirmed",None)
            finally:
                browser.close()
    except Exception:
        return "Rendered check deferred",None

def collect(token,state):
    """Separate official host; respect its own robots and retry instructions."""
    now=time.time()
    st=state.setdefault("official",{"term":0,"queue":[],"seen":{},"cooldown":0})
    stats={"discovered":0,"details":0,"matched_details":0,"reason":""}
    if now<st["cooldown"]:
        stats["reason"]="official site cooldown"
        return [],stats
    st["seen"]={k:v for k,v in st["seen"].items() if now-v<7*86400}
    jobs=[]
    def defer(reason,delay=21600):
        stats["reason"]=reason
        st["cooldown"]=time.time()+delay
    try:
        robots=requests.get(ROOT+"/robots.txt",headers={"User-Agent":USER_AGENT},timeout=15,allow_redirects=False)
        if robots.status_code==404:
            rp=RobotFileParser();rp.parse([])
        elif robots.status_code==200:
            rp=RobotFileParser();rp.parse(robots.text.splitlines())
        else:
            defer("robots unavailable HTTP "+str(robots.status_code))
            return jobs,stats
        def allowed(url):
            return rp.can_fetch(USER_AGENT,url)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser=pw.chromium.launch(headless=True)
            try:
                page=browser.new_page(user_agent=USER_AGENT)
                def navigate(url):
                    if not allowed(url):
                        defer("robots disallows URL")
                        return False
                    time.sleep(3)
                    response=page.goto(url,wait_until="domcontentloaded",timeout=25000)
                    if not response or response.status!=200:
                        status=response.status if response else "unknown"
                        defer("official HTTP "+str(status))
                        return False
                    if urlsplit(page.url).netloc!=urlsplit(ROOT).netloc:
                        defer("unexpected redirect")
                        return False
                    return True
                if not st["queue"]:
                    url=ROOT+"/us/en/results?"+urlencode({"careerareas":"Technology","searchQuery":TERMS[st["term"]]})
                    if not navigate(url):
                        return jobs,stats
                    try:
                        page.locator('a[href*="/jobs/R-"]').first.wait_for(state="attached",timeout=12000)
                    except Exception:
                        defer("no rendered requisition links; no coverage assumed")
                        return jobs,stats
                    links=page.locator("a[href]").evaluate_all("(els)=>els.map(e=>e.href)")
                    candidates=list(dict.fromkeys(x for x in (job_link(v) for v in links) if x))
                    stats["discovered"]=len(candidates)
                    st["queue"]=[u for u in candidates if u not in st["seen"]]
                    st["term"]=(st["term"]+1)%len(TERMS)
                for url in list(st["queue"])[:DETAIL_LIMIT]:
                    if not navigate(url):
                        break
                    stats["details"]+=1
                    job=extract(page.content(),url,token) if job_link(page.url)==url else None
                    if not job:
                        post=rendered_page_post(page,url)
                        if post:
                            job=custom.to_job(post,url,"Walmart")
                            if job:
                                job.ats="workday"; job.token=workday.token_for(token); job.id=url.rsplit('/',1)[-1]; job.url=url
                    if job:
                        jobs.append(job)
                        stats["matched_details"]+=1
                    else:
                        stats["reason"]="some details lacked confirmed official job evidence"
                    st["seen"][url]=now
                    st["queue"].remove(url)
            finally:
                browser.close()
    except Exception as exc:
        defer("official collector "+type(exc).__name__)
    return jobs,stats
