"""Configuration-driven bulk official job-index discovery with bounded shared search budget."""
import os,re,json
from datetime import datetime,timezone
from urllib.parse import urlsplit,parse_qs,urlencode
from . import posting_dates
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
 ("CVS Health","https://cvshealth.wd1.myworkdayjobs.com/en-US/CVS_Health_Careers",["cvshealth.wd1.myworkdayjobs.com","jobs.cvshealth.com"],"workday"),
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
    if p.netloc=="jobs.cvshealth.com":
        m=re.fullmatch(r"/us/en/job/(R\d+)(?:/[^/]+)?",path,re.I)
        return (m[1].upper(),"https://"+p.netloc+path) if m else ("","")
    if kind=="phenom":
        m=re.fullmatch(r"/us/en/job/([^/]+)(?:/[^/]+)?",path,re.I)
        if not m: return "",""
        j=m[1].upper()
        lowe=re.fullmatch(r"LOWEUSJR(\d+)EXTERNALENUS",j)
        if lowe and name=="Lowe's": j="JR-"+lowe[1]
        if not re.fullmatch(r"(?:JR-|R)\d+",j): return "",""
        return j,"https://"+p.netloc+path
    pattern={"depot":r"/job/(\d+)/[^/]+","phenom":r"/us/en/job/([A-Za-z0-9-]+)/[^/]+","workday":r"/(?:en-US/)?[^/]+/job/.+?_(R-?\d+(?:-\d+)?)","wayfair":r"/careers/job/[^/]+/(\d+-\d+)","etsy":r"/jobs/([a-z0-9-]+)"}[kind]
    m=re.fullmatch(pattern,path,re.I)
    if not m: return "",""
    jid=m[1]
    if kind=="etsy" and jid in ("search","engineering","home"): return "",""
    if kind=="phenom" and not re.fullmatch(r"(?:JR-|R)\d+",jid,re.I): return "",""
    return jid,"https://"+p.netloc+path

def candidate(spec,entries):
    # Target's shared title/experience/sponsorship evaluation, with broader US location recognition.
    entries=[dict(e) for e in entries]
    if spec[0]=="Costco":
        for e in entries:
            if re.fullmatch(r"Career Center(?:\s*[-|].*)?",str(e.get("title","")),re.I):
                m=re.search(r"(?im)^\s*(?:#+\s*)?((?:Senior\s+|Sr\.?\s+)?Software (?:Engineer|Developer)(?:\s*[-–]\s*[^\n]{1,70}|\s+\d+)?)\s*$",str(e.get("content","")))
                if m: e["title"]=m[1].strip()
    a=assess(entries)
    title=a["title"]; text="\n".join(str(e.get("content","")) for e in entries)
    titles=[str(e.get("title","")) for e in entries]
    # Do not let a global footer or a search query establish location.
    # Only title or leading excerpt (where job location is normally rendered).
    evidence=" ".join(titles)+"\n"+"\n".join(str(e.get("content",""))[:450] for e in entries)
    if FOREIGN.search(evidence): return None
    loc=LOC.search(evidence)
    location=a["location"] or (loc.group(0) if loc else "")
    if not location:
        m=re.search(r"\b([A-Za-z][A-Za-z .'-]{1,35}),\s*(Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|West Virginia|Wisconsin|Wyoming)\b",evidence,re.I)
        if m: location=m.group(0)
    if not location and spec[0]=="Lowe's" and re.search(r"Charlotte Technology Hub",evidence,re.I): location="Charlotte, NC"
    if not location and spec[0]=="Costco" and re.search(r"Issaquah \(Seattle\), WA",evidence,re.I): location="Issaquah, WA"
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
            if old and (any(eligibility.EXCLUDED_TITLE.search(str(e.get("title",""))) or eligibility.clearance_required(str(e.get("content",""))) or filters.no_sponsorship(str(e.get("content",""))) for e in entries) or any(n>8 for e in entries for n,_ in eligibility.requirements(str(e.get("content",""))))):
                updates.append((old[0],{**old[1],"status":"Excluded"})); seen.add(old[0])
            continue
        url=next((u for e in entries for i,u in [identity(spec,e.get("url"))] if i==jid),"")
        if not url: continue
        row={"job_key":"indexed:"+name.casefold()+":"+jid,"company":name,"title":a["title"],
             "location":a["location"],"tech_stack":a["tech"],"experience_required":", ".join(map(str,a["years"]))+" years (indexed)" if a["years"] else "Not confirmed",
             "sponsorship":a["sponsorship"],"job_url":url,"source":"tavily-index","status":PENDING,
             "match_reason":"Official indexed listing; verify full requirements and live application availability",
             "first_seen":now,"last_seen":now,"missing_runs":0,"tracking_status":"New","notes":""}
        row["posted_date"]=posting_dates.indexed(entries)
        if old:
            n,r=old; seen.add(n)
            row.update(job_key=r["job_key"],first_seen=r.get("first_seen") or now,tracking_status=r.get("tracking_status",""),notes=r.get("notes",""))
            row["posted_date"]=posting_dates.preserve(r.get("posted_date"),row["posted_date"])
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
    revised={"Costco","Lowe's","eBay","CVS Health"}
    revised_done={r[0] for r in lr[1:] if len(r)>=6 and r[5].startswith("v2:")}
    priority=[s for s in specs if s[0] in revised-revised_done]
    selected=priority or choose(specs,last); stopped=False; errors=[]
    for name,home,hosts,kind in specs:
        if name.casefold() not in registered:
            sheet.company_tab(sh,name)
            companies.append_row([name,home,"indexed",name.casefold(),"TRUE"],value_input_option="RAW")
            registered[name.casefold()]={"enabled":True,"ats_type":"indexed"}
    import gspread
    try: applied_rows=sh.worksheet("Applied jobs").get_all_values()
    except gspread.WorksheetNotFound: applied_rows=[]
    for spec in selected:
        name,home,hosts,kind=spec
        hits=[]; attempted=False; outcome="Cached only"
        if not stopped and budget and budget.reserve():
            attempted=True
            try:
                q=name+" software engineer software developer United States job qualifications location"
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
        if attempted and name in revised and outcome=="Search OK": outcome="v2: "+outcome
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
