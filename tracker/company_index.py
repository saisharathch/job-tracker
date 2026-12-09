"""Reusable indexed-company publication: official links, durable evidence, no direct site requests."""
import os,re,json
from datetime import datetime,timezone
from urllib.parse import urlsplit
import requests
from . import posting_dates
from . import sheet,filters,eligibility
from .tavily_budget import Budget
from .walmart_scheduled import merge, due
from .walmart_phase2 import NON_TARGET,CLOSED,TECH

TARGET={"name":"Target","home":"https://corporate.target.com/careers/career-areas/corporate/target-tech",
        "hosts":["corporate.target.com","target.wd5.myworkdayjobs.com"],
        "queries":["Target Tech senior engineer software Minneapolis","Target Tech engineer software development Brooklyn Park",
                   "Target senior engineer frontend backend checkout","Target engineer Java Kotlin React software US",
                   "Target senior software engineer remote US","Target engineer developer platform software Minnesota"]}
CACHE=["job_id","last_discovered","last_enriched","evidence_json"]
PENDING="Pending verification"
RID=re.compile(r"\bR\d{7,12}\b",re.I)
SW=re.compile(r"\b(?:software (?:engineering|development|engineer|developer)|backend|front[- ]?end|full[- ]?stack|microservices|REST APIs?|application development)\b",re.I)
TITLE=re.compile(r"\b(?:engineer|developer)\b",re.I)
LOC=re.compile(r"\b(?:Brooklyn Park|Minneapolis|Richfield|Eden Prairie|St\. Paul)\s*,?\s*(?:MN|Minnesota)\b|\b[A-Z][A-Za-z .-]{2,35},\s*(?:MN|CA|TX|WA|NY|NJ|IL|GA|VA|CO|MA|AR|FL)\b|\b(?:Remote[- ,]+(?:US|USA|United States))\b",re.I)
FOREIGN_LOC=re.compile(r"\b(?:Bengaluru|Bangalore|India|Hyderabad)\b",re.I)

def canonical(url):
    try: p=urlsplit(url or "")
    except ValueError: return ""
    if p.scheme!="https" or p.netloc not in TARGET["hosts"]: return ""
    if p.netloc=="corporate.target.com" and re.fullmatch(r"/jobs/w\d+/\d+/[^/]+/?",p.path):
        return "https://"+p.netloc+p.path.rstrip("/")
    if p.netloc=="target.wd5.myworkdayjobs.com" and re.fullmatch(r"/(?:en-US/)?targetcareers/job/[^?#]+",p.path,re.I) and RID.search(p.path.replace("_"," ")):
        return "https://"+p.netloc+p.path.rstrip("/")
    return ""

def identity(item):
    u=canonical(item.get("url"))
    if not u: return "", ""
    # Corporate page excerpts must explicitly identify this job, not a related listing.
    if "myworkdayjobs.com" in u:
        matches=RID.findall(u.replace("_"," "))
    else:
        matches=re.findall(r"\bJob\s*(?:Id|ID|Requisition)\s*[:#]?\s*(R\d{7,12})\b",str(item.get("content","")),re.I)
    ids=set(x.upper() for x in matches)
    if len(ids)==1: return ids.pop(),u
    # Stable corporate URL ID; later merge when requisition is supplied.
    if "corporate.target.com" in u: return "url:"+u,u
    return "", ""

def assess(entries):
    titles=[re.split(r"\s+(?:at TARGET|\| Target)\s*$",str(e.get("title","")),flags=re.I)[0].strip() for e in entries]
    title=next((t for t in titles if TITLE.search(t)),titles[0] if titles else "")
    texts=[str(e.get("content","")) for e in entries]
    years=sorted({n for t in texts for n,_ in eligibility.requirements(t)})
    location=next((m.group(0) for t in texts for m in LOC.finditer(t)),"")
    # Only positive location evidence from the listing text, not the search query.
    if not location and re.search(r"\b(?:Engineer\s*[-–]\s*US)\b",title,re.I): location="United States (title marker)"
    reason=""
    if any(eligibility.EXCLUDED_TITLE.search(t) or NON_TARGET.search(t) for t in titles): reason="Seniority or non-target role"
    elif not TITLE.search(title) or not (SW.search(title) or any(SW.search(t) for t in texts)): reason="Software role not established"
    elif any(CLOSED.search(t) for t in texts): reason="Indexed closure"
    elif any(eligibility.clearance_required(t) for t in texts): reason="Security clearance mentioned"
    elif any(filters.no_sponsorship(t) for t in texts): reason="Explicit no sponsorship"
    elif any(n>8 for n in years): reason="Experience over 8 or ambiguous"
    elif any(FOREIGN_LOC.search(t[:400]) for t in texts) or FOREIGN_LOC.search(title): reason="Foreign location evidence"
    elif not location: reason="US location not established"
    return {"title":title,"location":location,"years":years,"reason":reason,
            "sponsorship":"Available (stated)" if any(filters.sponsorship_status(t)=="Available (stated)" for t in texts) else "Not specified",
            "tech":", ".join(t for t in TECH if any(re.search(r"(?<!\w)"+re.escape(t)+r"(?!\w)",x,re.I) for x in texts))}

def search(key,q,hosts):
    r=requests.post("https://api.tavily.com/search",headers={"Authorization":"Bearer "+key},
        json={"query":q,"include_domains":hosts,"search_depth":"basic","max_results":20,
              "include_answer":False,"include_raw_content":False,"auto_parameters":False},timeout=30,allow_redirects=False)
    if r.status_code!=200: raise RuntimeError("Tavily HTTP "+str(r.status_code))
    results=r.json().get("results")
    if not isinstance(results,list): raise ValueError("Invalid search results")
    return results

def ingest(cache,items,now):
    for e in items:
        if not isinstance(e,dict): continue
        jid,u=identity(e)
        if not jid: continue
        # Resolve corporate URL aliases when exact requisition evidence arrives.
        alias="url:"+u
        if jid.startswith("url:"):
            jid=next((k for k,v in cache.items() if not k.startswith("url:") and any(canonical(x.get("url"))==u for x in v[2])),jid)
        elif alias in cache:
            old=cache.pop(alias)
            v=cache.setdefault(jid,old)
            v[2]=merge(v[2],old[2])
        v=cache.setdefault(jid,["","",[]])
        v[0]=str(now); v[2]=merge(v[2],[dict(e,url=u)])

def plan(existing,cache,now,applied=()):
    by_id={str(r.get("job_key","")).rsplit(":",1)[-1]:(n,r) for n,r in existing}
    by_url={canonical(r.get("job_url")):(n,r) for n,r in existing if canonical(r.get("job_url"))}
    updates=[]; appends=[]; seen=set()
    for jid,v in sorted(cache.items()):
        # Require actual requisition ID for publication, so alternate official URLs cannot duplicate it.
        if jid.startswith("url:"): continue
        a=assess(v[2])
        urls=[canonical(e.get("url")) for e in v[2]]
        url=next((u for u in urls if u and "corporate.target.com" in u),next((u for u in urls if u),""))
        old=by_id.get(jid) or by_url.get(url)
        if old and (old[0] in seen or old[1].get("status")!=PENDING): continue
        if jid in applied and not old: continue
        if a["reason"] or not url:
            if old and a["reason"] not in ("US location not established","Software role not established"):
                updates.append((old[0],{**old[1],"status":"Excluded"})); seen.add(old[0])
            continue
        row={"job_key":"workday:https://target.wd5.myworkdayjobs.com/targetcareers:"+jid,
             "company":"Target","title":a["title"],"location":a["location"],"tech_stack":a["tech"],
             "experience_required":", ".join(map(str,a["years"]))+" years (indexed)" if a["years"] else "Not confirmed",
             "sponsorship":a["sponsorship"],"job_url":url,"source":"tavily-index","status":PENDING,
             "match_reason":"Official indexed evidence; verify full requirements and application availability",
             "first_seen":now,"last_seen":now,"missing_runs":0,"tracking_status":"New","notes":""}
        row["posted_date"]=posting_dates.indexed(v[2])
        if old:
            n,prior=old; seen.add(n)
            row.update(job_key=prior["job_key"],first_seen=prior.get("first_seen") or now,
                       tracking_status=prior.get("tracking_status",""),notes=prior.get("notes",""))
            row["posted_date"]=posting_dates.preserve(prior.get("posted_date"),row["posted_date"])
            updates.append((n,row))
        else: appends.append(row)
    return updates,appends

def run():
    import gspread
    sh=sheet.connect(); companies=sh.worksheet("Companies")
    matches=[c for c in sheet.read_companies(companies) if c["company"].casefold()=="target"]
    if matches and not matches[0]["enabled"]:
        print("Target disabled; skipped"); return
    ws=sheet._get_or_create(sh,"Target index cache",CACHE)
    rows=ws.get_all_values()
    if rows[0]!=CACHE: raise ValueError("Target cache header mismatch")
    cache={r[0]:[r[1],r[2],json.loads(r[3])] for r in rows[1:] if len(r)>=4}
    now=datetime.now(timezone.utc); ts=now.timestamp()
    key=os.getenv("TAVILY_API_KEY",""); attempts=0; error=""
    try:
        budget=Budget(sh) if key else None
        def ask(q):
            nonlocal attempts
            if not budget or not budget.reserve(): return None
            attempts+=1
            return search(key,q,TARGET["hosts"])
        start=(int(ts//21600)*2)%len(TARGET["queries"])
        for i in range(2):
            hits=ask(TARGET["queries"][(start+i)%len(TARGET["queries"])])
            if hits is None: break
            ingest(cache,hits,ts)
        pending=sorted((j for j,v in cache.items() if due(v[1],ts) and (j.startswith("url:") or not assess(v[2])["reason"])),
                       key=lambda j:(float(cache[j][1] or 0),j))
        for j in pending[:1]:
            v=cache[j]; q=j[4:] if j.startswith("url:") else j
            hits=ask('Target careers "'+q+'" job id software engineer location qualifications sponsorship')
            if hits is None: break
            v[1]=str(ts)
            # Exact identity or same corporate URL only.
            urls={canonical(e.get("url")) for e in v[2]}
            ingest(cache,[e for e in hits if isinstance(e,dict) and (identity(e)[0]==j or (identity(e)[1] and identity(e)[1] in urls))],ts)
    except Exception as exc:
        error=type(exc).__name__
        if isinstance(exc,RuntimeError) and str(exc).startswith("Tavily HTTP "): error=str(exc)
    data=[[j,v[0],v[1],json.dumps(v[2],ensure_ascii=False)] for j,v in sorted(cache.items())]
    if len(data)+1>ws.row_count: ws.resize(rows=len(data)+100)
    ws.update([CACHE]+data,"A1",value_input_option="RAW")
    if len(rows)>len(data)+1: ws.batch_clear([f"A{len(data)+2}:D{len(rows)}"])
    ws.hide()
    jobs=sheet.company_tab(sh,"Target")
    def read():
        return [(i,dict(zip(sheet.COMPANY_JOB_HEADERS,r))) for i,r in enumerate(jobs.get_all_values()[1:],2)]
    applied=set()
    try:
        ar=sh.worksheet("Applied jobs").get_all_values()
        for raw in ar[1:]:
            d=dict(zip(ar[0],raw))
            if d.get("company","").casefold()=="target": applied.add(d.get("job_key","").rsplit(":",1)[-1])
    except gspread.WorksheetNotFound: pass
    updates,appends=plan(read(),cache,now.strftime("%Y-%m-%d %H:%M"),applied)
    sheet.apply_changes(jobs,updates,appends,sheet.COMPANY_JOB_HEADERS)
    sheet.filter_unapplied(sh,jobs)
    actual=read()
    if not {r["job_key"] for r in appends}.issubset({r.get("job_key") for _,r in actual}):
        raise RuntimeError("Target publication readback failed")
    if not matches and actual:
        companies.append_row(["Target",TARGET["home"],"indexed","target","TRUE"],value_input_option="RAW")
    elif matches and matches[0]["ats_type"]!="indexed":
        companies.update([["indexed","target"]],f"C{matches[0]['row']}:D{matches[0]['row']}",value_input_option="RAW")
    if attempts:
        from .company_directory import TARGET_LOG, TARGET_LOG_HEADERS
        log = sheet._get_or_create(sh, TARGET_LOG, TARGET_LOG_HEADERS)
        log.append_row(["Target", now.isoformat(), "Search error" if error else "Search OK"], value_input_option="RAW")
    print(f"Target publication: searches={attempts}, cache={len(cache)}, new={len(appends)}, updated={len(updates)}, pending={sum(r.get('status')==PENDING for _,r in actual)}, readback=OK, error={error or 'none'}",flush=True)
    if error: raise RuntimeError("Target discovery stopped: "+error)

if __name__=="__main__": run()

