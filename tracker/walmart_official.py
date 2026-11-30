"""Bounded discovery from Walmart's public career pages; no access-control bypass."""
import re
import time
from urllib.parse import urlsplit, urljoin, urlencode
from urllib.robotparser import RobotFileParser
import requests
from . import custom, chewy, workday
from .adapters import clean_html

ROOT="https://careers.walmart.com"
USER_AGENT="job-tracker/1.0"
JOB_PATH=re.compile(r"/us/en/jobs/(R-\d+)/?$",re.I)
TERMS=("software engineer","software developer","frontend engineer","backend engineer","full stack engineer","application developer")
DETAIL_LIMIT=12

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
                    job=extract(page.content(),url,token)
                    if job:
                        jobs.append(job)
                        stats["matched_details"]+=1
                    else:
                        stats["reason"]="some details lacked usable JobPosting markup"
                    st["seen"][url]=now
                    st["queue"].remove(url)
            finally:
                browser.close()
    except Exception as exc:
        defer("official collector "+type(exc).__name__)
    return jobs,stats
