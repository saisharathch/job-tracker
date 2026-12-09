"""Official structured job evidence; bounded, read-only, no paid search calls."""
import re,time
from collections import Counter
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
    keys=Counter(row.get("job_key") for _,_,row in rows)

    for name,n,row in rows:
        key=row.get("job_key")
        if not key or keys[key]!=1 or row.get("company")!=name: continue
        if row.get("status") not in ("Active","Pending verification") or not sheet.needs_application(row): continue
        if not approved(name,row.get("job_url","")): continue
        old=state.get(row["job_key"],[])
        if old and len(old)>=7 and old[1:3]==[name,row["job_url"]] and old[6]>now.isoformat(): continue
        due.append((old[3] if old else "",name,n,row))
    due.sort(key=lambda x:(x[0],x[3].get("status")!="Pending verification",x[1],x[3]["job_key"]))
    selected=[]; counts={}
    for _,name,n,row in due:
        host=urlsplit(row["job_url"]).netloc
        if counts.get(host,0)>=HOST_CAP: continue
        selected.append((name,n,row)); counts[host]=counts.get(host,0)+1
        if len(selected)>=CAP: break
    return selected
SOURCE_BATCH=6

def company_rows(sh,tabs,names):
    """Use bounded batch reads; a missing response must not shift row identities."""
    names=list(dict.fromkeys(name for name in names if name in tabs))
    from gspread.utils import rowcol_to_a1
    rows=[]
    for offset in range(0,len(names),SOURCE_BATCH):
        chunk=names[offset:offset+SOURCE_BATCH]
        ranges=["'"+name.replace("'","''")+"'!A:"+rowcol_to_a1(1,min(tabs[name].col_count,len(sheet.COMPANY_JOB_HEADERS)))[:-1] for name in chunk]
        payload=sh.values_batch_get(ranges,params={"valueRenderOption":"FORMATTED_VALUE","majorDimension":"ROWS"})
        entries=payload.get("valueRanges",[])
        if len(entries)!=len(chunk):
            raise ValueError("Incomplete verification source batch")
        for name,entry in zip(chunk,entries):
            returned=entry.get("range","").rsplit("!",1)[0]
            if returned.startswith("'") and returned.endswith("'"):
                returned=returned[1:-1].replace("''","'")
            if returned!=name:
                raise ValueError("Unexpected verification source range")
            values=entry.get("values",[])
            if not values or not sheet.company_headers(values[0]):
                raise ValueError("Verification company header mismatch")
            rows.extend((name,n,dict(zip(values[0],raw))) for n,raw in enumerate(values[1:],2) if any(raw))
    return rows

def reconcile(name,proposals,values):
    """Re-resolve by key; never apply evidence to a changed or ambiguous record."""
    if not values or not sheet.company_headers(values[0]):
        raise ValueError("Verification write header mismatch")
    existing=[(n,dict(zip(values[0],raw))) for n,raw in enumerate(values[1:],2) if any(raw)]
    by_key={}
    for n,row in existing:
        by_key.setdefault(row.get("job_key"),[]).append((n,row))
    updates=[]; skipped=set()
    fields=set(sheet.SCRAPER_COLS)|set(sheet.SCRAPER_EXTRA_HEADERS)
    for original,patch in proposals:
        key=original["job_key"]
        matches=by_key.get(key,[])
        if len(matches)!=1:
            skipped.add(key); continue
        n,current=matches[0]
        if (current.get("company")!=name or not sheet.needs_application(current)
                or any(sheet._cell_text(current.get(f))!=sheet._cell_text(original.get(f)) for f in fields)):
            skipped.add(key); continue
        changed={f:v for f,v in patch.items() if f in fields and f in values[0]
                 and sheet._cell_text(v)!=sheet._cell_text(current.get(f))}
        if changed:
            updates.append((n,{**current,**changed}))
    return existing,updates,skipped

def run():
    sh=sheet.connect(); now=datetime.now(timezone.utc)
    ws=sheet._get_or_create(sh,"Job verification",HEADERS)
    raw=ws.get_all_values()
    if not raw or raw[0]!=HEADERS: raise ValueError("Verification headers mismatch")
    state={r[0]:r for r in raw[1:] if len(r)>=7}
    tabs={w.title:w for w in sh.worksheets()}
    names=[c["company"] for c in sheet.read_companies(tabs["Companies"]) if c["enabled"]]
    rows=company_rows(sh,tabs,names)
    selected=choose(rows,state,now); counts={}; proposals={}; next_state={}
    for name,_,row in selected:
        url=row["job_url"]; evidence=""; patch={}
        try:
            outcome,html=retrieve(url)
            if outcome=="OK": outcome,patch,evidence=assess_page(row,html,now)
        except Exception as exc:
            outcome="Deferred "+type(exc).__name__
        delay=7 if outcome.startswith("Description verified") or outcome in ("Excluded","Expired stated date","Robots disallowed") else 2
        next_state[row["job_key"]]=[row["job_key"],name,url,now.isoformat(),outcome,evidence,(now+timedelta(days=delay)).isoformat()]
        if patch: proposals.setdefault(name,[]).append((row,patch))
        counts[outcome]=counts.get(outcome,0)+1
    written=0; deferred=0
    for name,items in proposals.items():
        tab=sheet.company_tab(sh,name,tabs)
        existing,updates,skipped=reconcile(name,items,tab.get_all_values())
        for key in skipped:
            next_state.pop(key,None)
        deferred+=len(skipped)
        if not updates: continue
        sheet.apply_changes(tab,updates,[],sheet.COMPANY_JOB_HEADERS,existing=existing)
        actual={}
        for raw_row in tab.get_all_values()[1:]:
            if len(raw_row)>1 and raw_row[1]:
                actual.setdefault(raw_row[1],[]).append(dict(zip(sheet.COMPANY_JOB_HEADERS,raw_row)))
        for _,row in updates:
            matches=actual.get(row["job_key"],[])
            if len(matches)!=1 or any(matches[0].get(f)!=row.get(f) for f in ("company","job_url","status")):
                raise RuntimeError(name+" verification readback failed")
        written+=len(updates)
        sheet.filter_unapplied(sh,tab)
    if next_state:
        state.update(next_state)
        data=list(state.values())
        if len(data)+1>ws.row_count: ws.resize(rows=len(data)+100)
        ws.update([HEADERS]+data,"A1",value_input_option="RAW")
    print(f"Job verification: selected={len(selected)}, HTTP={REQUESTS}, updated={written}, changed records deferred={deferred}, outcomes={counts}, readback=OK",flush=True)
if __name__=="__main__": run()
