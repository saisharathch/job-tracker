"""Official structured job evidence; bounded, read-only, no paid search calls."""
import re,time
from datetime import datetime,timezone,date,timedelta
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser
import requests
from . import sheet,custom,filters,eligibility,matcher,enrich
from .adapters import clean_html
from .bulk_index import COMPANIES,identity
from .company_index import canonical as target_url,SW,TITLE
from .walmart_phase2 import canonical as walmart_url,NON_TARGET
HEADERS=["job_key","company","official_url","last_checked_utc","outcome","evidence","next_check_utc"]
CAP=12
HOST_CAP=2
USER_AGENT="job-tracker/1.0"
ROBOTS={}
BLOCKED=set()
REQUESTS=0
MAX_HTTP=24
def approved(company,url):
    if company=="Walmart": return bool(url) and walmart_url(url)==url
    if company=="Target": return bool(target_url(url))
    spec=next((s for s in COMPANIES if s[0]==company),None)
    return bool(spec and identity(spec,url)[0])
def get(url):
    global REQUESTS
    if REQUESTS>=MAX_HTTP: raise RuntimeError("HTTP cap")
    REQUESTS+=1
    time.sleep(1)
    return requests.get(url,headers={"User-Agent":USER_AGENT},timeout=(5,10),allow_redirects=False)
def retrieve(url):
    p=urlsplit(url); host=p.netloc; root="https://"+host
    if host in BLOCKED: return "Deferred host",""
    if host not in ROBOTS:
        r=get(root+"/robots.txt")
        if r.status_code==200:
            rp=RobotFileParser(); rp.parse(r.text.splitlines()); ROBOTS[host]=rp
        elif r.status_code in (404,410):
            rp=RobotFileParser(); rp.parse([]); ROBOTS[host]=rp
        else:
            BLOCKED.add(host); return "Robots unavailable",""
    if not ROBOTS[host].can_fetch(USER_AGENT,url): return "Robots disallowed",""
    r=get(url)
    if r.status_code in (401,403,429,503):
        BLOCKED.add(host); return "Access deferred HTTP "+str(r.status_code),""
    if r.status_code!=200: return "Unverified HTTP "+str(r.status_code),""
    if len(r.content)>4_000_000: return "Oversized page",""
    return "OK",r.text
def matching_post(row,html):
    url=row["job_url"]; jid=row.get("job_key","").rsplit(":",1)[-1].upper()
    candidates=[]
    for p in custom.parse_jsonld(html):
        ident=p.get("identifier")
        pid=str(ident.get("value","") if isinstance(ident,dict) else ident or "").upper()
        pu=p.get("url") or ""
        if pid and pid!=jid: continue
        if pid==jid or (isinstance(pu,str) and pu and pu.rstrip("/")==url.rstrip("/")):
            org=p.get("hiringOrganization") or {}
            name=str(org.get("name","") if isinstance(org,dict) else org)
            if name and not re.search(re.escape(row["company"].replace("'","")),name.replace("'",""),re.I): continue
            candidates.append(p)
    return candidates[0] if len(candidates)==1 else None
def assess_page(row,html,now):
    p=matching_post(row,html)
    if not p: return "No matching structured description",{}, ""
    raw=clean_html(p.get("description") or "")
    title=str(p.get("title") or "").strip()
    valid=str(p.get("validThrough") or "")[:10]
    try:
        if date.fromisoformat(valid)<now.date():
            return "Expired stated date",{"status":"Closed"},"validThrough="+valid
    except ValueError: pass
    if len(raw)<250 or not title: return "Incomplete description",{},""
    loc,remote=custom._location(p)
    why=eligibility.reason(title,raw)
    if any(n>8 for n,_ in eligibility.requirements(raw)): why="Required experience exceeds 8 or ambiguous"
    if NON_TARGET.search(title) or re.search(r"\b(?:security engineer|network engineer|hardware engineer|intern|contractor)\b",title,re.I): why="Non-target role"
    if filters.no_sponsorship(raw): why="Explicit no sponsorship"
    if loc and filters.FOREIGN.search(loc) and not filters.confirmed_us(loc): why="Non-US location"
    if why: return "Excluded",{"status":"Excluded","match_reason":why},why
    if not loc or not filters.confirmed_us(loc): return "US location unconfirmed",{},""
    if not TITLE.search(title) or not (SW.search(title) or SW.search(raw)): return "Software role unconfirmed",{},""
    m=matcher.classify(title,raw)
    if not m: return "Role match unconfirmed",{},""
    score,missing=enrich.resume_match(m["tech_stack"])
    patch={**m,"title":title,"location":loc,"remote":"Yes" if remote else "",
           "experience_required":enrich.experience(raw),"sponsorship":filters.sponsorship_status(raw),
           "resume_skill_match_pct":score,"missing_resume_skills":missing,
           "match_reason":"Official structured description; live application not confirmed; "+m["match_reason"]}
    from .posting_dates import exact,preserve
    posted=exact(p.get("datePosted"),now.date())
    if posted: patch["posted_date"]=preserve(row.get("posted_date"),posted,now.date())
    salary=custom._salary(p,raw)
    if salary: patch["salary"]=salary
    from .compensation import employment_type
    kind=employment_type(p.get("employmentType"),raw,title)
    if kind: patch["employment_type"]=kind
    return "Description verified; availability unconfirmed",patch,raw[:12000]
def choose(rows,state,now):
    due=[]
    for name,n,row in rows:
        if row.get("status") not in ("Active","Pending verification") or not sheet.needs_application(row): continue
        if not approved(name,row.get("job_url","")): continue
        old=state.get(row["job_key"],[])
        if old and len(old)>=7 and old[6]>now.isoformat(): continue
        due.append((old[3] if old else "",name,n,row))
    due.sort(key=lambda x:(x[0],x[3].get("status")!="Pending verification",x[1],x[3]["job_key"]))
    selected=[]; counts={}
    for _,name,n,row in due:
        host=urlsplit(row["job_url"]).netloc
        if counts.get(host,0)>=HOST_CAP: continue
        selected.append((name,n,row)); counts[host]=counts.get(host,0)+1
        if len(selected)>=CAP: break
    return selected
def run():
    sh=sheet.connect(); now=datetime.now(timezone.utc)
    ws=sheet._get_or_create(sh,"Job verification",HEADERS)
    raw=ws.get_all_values()
    if not raw or raw[0]!=HEADERS: raise ValueError("Verification headers mismatch")
    state={r[0]:r for r in raw[1:] if len(r)>=7}
    tabs={w.title:w for w in sh.worksheets()}
    rows=[]
    for c in sheet.read_companies(tabs["Companies"]):
        name=c["company"]
        if not c["enabled"] or name not in tabs: continue
        vals=tabs[name].get_all_values()
        if not vals or not sheet.company_headers(vals[0]): continue
        rows.extend((name,n,dict(zip(vals[0],v))) for n,v in enumerate(vals[1:],2) if len(v)>1 and v[1])
    selected=choose(rows,state,now); counts={}; updates={}
    for name,n,row in selected:
        url=row["job_url"]; evidence=""; patch={}
        try:
            outcome,html=retrieve(url)
            if outcome=="OK": outcome,patch,evidence=assess_page(row,html,now)
        except Exception as exc:
            outcome="Deferred "+type(exc).__name__
        delay=7 if outcome.startswith("Description verified") or outcome in ("Excluded","Expired stated date","Robots disallowed") else 2
        state[row["job_key"]]=[row["job_key"],name,url,now.isoformat(),outcome,evidence,(now+timedelta(days=delay)).isoformat()]
        if patch: updates.setdefault(name,[]).append((n,{**row,**patch}))
        counts[outcome]=counts.get(outcome,0)+1
    for name,items in updates.items():
        tab=sheet.company_tab(sh,name,tabs)
        sheet.apply_changes(tab,items,[],sheet.COMPANY_JOB_HEADERS)
        actual={r[1]:dict(zip(sheet.COMPANY_JOB_HEADERS,r)) for r in tab.get_all_values()[1:] if len(r)>1}
        for _,r in items:
            if actual.get(r["job_key"],{}).get("status")!=r["status"]: raise RuntimeError(name+" verification readback failed")
        sheet.filter_unapplied(sh,tab)
    data=list(state.values())
    if len(data)+1>ws.row_count: ws.resize(rows=len(data)+100)
    ws.update([HEADERS]+data,"A1",value_input_option="RAW")
    print(f"Job verification: selected={len(selected)}, HTTP={REQUESTS}, updated={sum(map(len,updates.values()))}, outcomes={counts}, readback=OK",flush=True)
if __name__=="__main__": run()
