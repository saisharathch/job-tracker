"""Configuration-driven bulk official job-index discovery with bounded shared search budget."""
import os,re,json
from datetime import datetime,timezone
from urllib.parse import urlsplit,parse_qs,urlencode
from . import sheet,eligibility,filters
from .company_index import assess,search,PENDING
from .walmart_scheduled import merge
from .tavily_budget import Budget
# name, careers entry, exact listing hosts, parser
COMPANIES=[
 ("Costco","https://careers.costco.com/jobs",["phf.tbe.taleo.net"],"costco"),
 ("Home Depot","https://careers.homedepot.com/career-areas/technology/",["careers.homedepot.com"],"depot"),
 ("Lowe's","https://talent.lowes.com/us/en/software-engineering-jobs",["talent.lowes.com"],"phenom"),
 ("Best Buy","https://sjobs.brassring.com/TGnewUI/Search/home/HomeWithPreLoad?partnerid=25632&siteid=5649",["sjobs.brassring.com"],"bestbuy"),
 ("Nordstrom","https://nordstrom.wd501.myworkdayjobs.com/en-US/nordstrom_careers",["nordstrom.wd501.myworkdayjobs.com"],"workday"),
 ("Wayfair","https://www.wayfair.com/careers/jobs",["www.wayfair.com"],"wayfair"),
 ("eBay","https://jobs.ebayinc.com/us/en/c/engineering-jobs",["jobs.ebayinc.com"],"phenom"),
 ("Etsy","https://careers.etsy.com/jobs/search/engineering",["careers.etsy.com"],"etsy"),
 ("CVS Health","https://cvshealth.wd1.myworkdayjobs.com/en-US/CVS_Health_Careers",["cvshealth.wd1.myworkdayjobs.com"],"workday"),
 ("PayPal","https://paypal.wd1.myworkdayjobs.com/en-US/jobs",["paypal.wd1.myworkdayjobs.com"],"workday"),
]
CACHE=["company","id","last_discovered","evidence_json"]
LOG=["company","last_attempt_utc","results","published","pending","outcome"]
STATES="AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC"
LOC=re.compile(r"\b[A-Z][A-Za-z .'-]{1,35},\s*(?:"+STATES+r")\b|\b(?:United States|U\.S\.A\.|US Remote|Remote US)\b")
FOREIGN=re.compile(r"\b(?:Canada|Toronto|Vancouver|India|Bengaluru|Bangalore|Hyderabad|Mexico City|Ireland|Dublin|London|United Kingdom|Japan|Tokyo|Germany|Berlin|Poland|China|Singapore|Australia|Israel|France|Paris)\b",re.I)
NONROLE=re.compile(r"\b(?:intern(?:ship)?|contractor|temporary|data engineer|machine learning|QA|quality assurance|test engineer|architect|security engineer|network engineer|hardware engineer|embedded|systems engineer)\b",re.I)

def identity(spec,url):
    name,home,hosts,kind=spec
    try: p=urlsplit(url or "")
    except ValueError: return "",""
    if p.scheme!="https" or p.netloc not in hosts: return "",""
    path=p.path.rstrip("/")
    q=parse_qs(p.query)
    jid=""
    if kind=="costco":
        if path!="/phf02/ats/careers/v2/viewRequisition" or q.get("org")!=["COSTCO"] or not re.fullmatch(r"\d+",q.get("rid",[""])[0]): return "",""
        jid=q["rid"][0]
        return jid,"https://"+p.netloc+path+"?"+urlencode({"cws":q.get("cws",["41"])[0],"org":"COSTCO","rid":jid})
    if kind=="bestbuy":
        if path.lower()!="/tgnewui/search/home/homewithpreload" or q.get("partnerid")!=["25632"] or q.get("siteid")!=["5649"] or q.get("PageType")!=["JobDetails"]: return "",""
        jid=q.get("jobid",[""])[0]
        if not re.fullmatch(r"\d+",jid): return "",""
        return jid,"https://"+p.netloc+path+"?"+urlencode({"PageType":"JobDetails","jobid":jid,"partnerid":"25632","siteid":"5649"})
    pattern={"depot":r"/job/(\d+)/[^/]+","phenom":r"/us/en/job/([A-Za-z0-9-]+)/[^/]+","workday":r"/(?:en-US/)?[^/]+/job/.+?_(R-?\d+(?:-\d+)?)","wayfair":r"/careers/job/[^/]+/(\d+-\d+)","etsy":r"/jobs/([a-z0-9-]+)"}[kind]
    m=re.fullmatch(pattern,path,re.I)
    if not m: return "",""
    jid=m[1]
    if kind=="etsy" and jid in ("search","engineering","home"): return "",""
    if kind=="phenom" and not re.fullmatch(r"(?:JR-|R)\d+",jid,re.I): return "",""
    return jid,"https://"+p.netloc+path

def candidate(spec,entries):
    # Target's shared title/experience/sponsorship evaluation, with broader US location recognition.
    a=assess(entries)
    title=a["title"]; text="\n".join(str(e.get("content","")) for e in entries)
    titles=[str(e.get("title","")) for e in entries]
    # Do not let a global footer or a search query establish location.
    # Only title or leading excerpt (where job location is normally rendered).
    evidence=" ".join(titles)+"\n"+"\n".join(str(e.get("content",""))[:450] for e in entries)
    if FOREIGN.search(evidence): return None
    loc=LOC.search(evidence)
    location=a["location"] or (loc.group(0) if loc else "")
    if not location or (a["reason"] and a["reason"]!="US location not established"): return None
    if NONROLE.search(title) or eligibility.EXCLUDED_TITLE.search(title): return None
    if any(filters.no_sponsorship(str(e.get("content",""))) for e in entries): return None
    if any(n>8 for n,_ in eligibility.requirements(text)): return None
    return dict(a,location=location)

def plan(spec,existing,cache,now,applied=()):
    name=spec[0]
    byid={r.get("job_key","").rsplit(":",1)[-1]:(n,r) for n,r in existing}
    byurl={identity(spec,r.get("job_url"))[0]:(n,r) for n,r in existing if identity(spec,r.get("job_url"))[0]}
    updates=[]; appends=[]; seen=set()
    for jid,entries in sorted(cache.items()):
        old=byid.get(jid) or byurl.get(jid)
        if old and (old[0] in seen or old[1].get("status")!=PENDING): continue
        if jid in applied and not old: continue
        a=candidate(spec,entries)
        if not a:
            # Only definite disqualifiers exclude previous pending rows; incomplete index evidence is not closure.
            if old and (any(eligibility.EXCLUDED_TITLE.search(str(e.get("title",""))) or filters.no_sponsorship(str(e.get("content",""))) for e in entries) or any(n>8 for e in entries for n,_ in eligibility.requirements(str(e.get("content",""))))):
                updates.append((old[0],{**old[1],"status":"Excluded"})); seen.add(old[0])
            continue
        url=next((u for e in entries for i,u in [identity(spec,e.get("url"))] if i==jid),"")
        if not url: continue
        row={"job_key":"indexed:"+name.casefold()+":"+jid,"company":name,"title":a["title"],
             "location":a["location"],"tech_stack":a["tech"],"experience_required":", ".join(map(str,a["years"]))+" years (indexed)" if a["years"] else "Not confirmed",
             "sponsorship":a["sponsorship"],"job_url":url,"source":"tavily-index","status":PENDING,
             "match_reason":"Official indexed listing; verify full requirements and live application availability",
             "first_seen":now,"last_seen":now,"missing_runs":0,"tracking_status":"New","notes":""}
        if old:
            n,r=old; seen.add(n)
            row.update(job_key=r["job_key"],first_seen=r.get("first_seen") or now,tracking_status=r.get("tracking_status",""),notes=r.get("notes",""))
            updates.append((n,row))
        else: appends.append(row)
    return updates,appends

def choose(specs,last,cap=2):
    # First pass covers all ten; subsequent runs refresh least recently attempted.
    unseen=[s for s in specs if s[0] not in last]
    return unseen if unseen else sorted(specs,key=lambda s:(last[s[0]],s[0]))[:cap]

def run():
    sh=sheet.connect(); companies=sh.worksheet("Companies")
    registered={c["company"].casefold():c for c in sheet.read_companies(companies)}
    specs=[s for s in COMPANIES if s[0].casefold() not in registered or (registered[s[0].casefold()]["enabled"] and registered[s[0].casefold()]["ats_type"]=="indexed")]
    if not specs: return
    ws=sheet._get_or_create(sh,"Bulk index cache",CACHE)
    log=sheet._get_or_create(sh,"Bulk discovery log",LOG)
    raw=ws.get_all_values(); lr=log.get_all_values()
    if raw[0]!=CACHE or lr[0]!=LOG: raise ValueError("Bulk cache/log header mismatch")
    cache={(r[0],r[1]):[r[2],json.loads(r[3])] for r in raw[1:] if len(r)>=4}
    last={r[0]:r[1] for r in lr[1:] if len(r)>=2 and r[1]}
    key=os.getenv("TAVILY_API_KEY",""); budget=Budget(sh) if key else None
    now=datetime.now(timezone.utc); stamp=now.isoformat()
    selected=choose(specs,last); stopped=False; errors=[]
    import gspread
    try: applied_rows=sh.worksheet("Applied jobs").get_all_values()
    except gspread.WorksheetNotFound: applied_rows=[]
    for spec in selected:
        name,home,hosts,kind=spec
        hits=[]; attempted=False; outcome="Cached only"
        if not stopped and budget and budget.reserve():
            attempted=True
            try:
                q=name+" senior software engineer backend frontend full stack developer United States careers"
                hits=search(key,q,hosts); outcome="Search OK"
                for e in hits:
                    if not isinstance(e,dict): continue
                    jid,url=identity(spec,e.get("url"))
                    if not jid: continue
                    v=cache.setdefault((name,jid),[stamp,[]]); v[0]=stamp
                    v[1]=merge(v[1],[dict(e,url=url)])
            except Exception as exc:
                stopped=True; outcome=type(exc).__name__; errors.append(name+": "+outcome)
        data=[[n,j,v[0],json.dumps(v[1],ensure_ascii=False)] for (n,j),v in sorted(cache.items())]
        if len(data)+1>ws.row_count: ws.resize(rows=len(data)+100)
        ws.update([CACHE]+data,"A1",value_input_option="RAW")
        subset={j:v[1] for (n,j),v in cache.items() if n==name}
        # Register only after an actual qualifying listing is written and read back.
        if not subset and name.casefold() not in registered:
            if attempted: log.append_row([name,stamp,len(hits),0,0,outcome],value_input_option="RAW")
            print(f"Bulk {name}: no official detail results; {outcome}",flush=True)
            continue
        jobs=sheet.company_tab(sh,name)
        def read():
            return [(i,dict(zip(sheet.COMPANY_JOB_HEADERS,r))) for i,r in enumerate(jobs.get_all_values()[1:],2)]
        applied=set()
        if applied_rows:
            for rawrow in applied_rows[1:]:
                d=dict(zip(applied_rows[0],rawrow))
                if d.get("company","").casefold()==name.casefold():
                    applied.add(d.get("job_key","").rsplit(":",1)[-1])
                    j,_=identity(spec,d.get("job_url"))
                    if j: applied.add(j)
        u,a=plan(spec,read(),subset,now.strftime("%Y-%m-%d %H:%M"),applied)
        sheet.apply_changes(jobs,u,a,sheet.COMPANY_JOB_HEADERS); sheet.filter_unapplied(sh,jobs)
        actual=read(); keys={r.get("job_key") for _,r in actual}
        if not {r["job_key"] for r in a}.issubset(keys): raise RuntimeError(name+" readback failed")
        pending=sum(r.get("status")==PENDING for _,r in actual)
        if actual and name.casefold() not in registered:
            companies.append_row([name,home,"indexed",name.casefold(),"TRUE"],value_input_option="RAW")
        if attempted: log.append_row([name,stamp,len(hits),len(a),pending,outcome],value_input_option="RAW")
        print(f"Bulk {name}: cache={len(subset)}, new={len(a)}, pending={pending}, readback=OK, {outcome}",flush=True)
    ws.hide()
    if errors: raise RuntimeError("; ".join(errors))

if __name__=="__main__": run()
