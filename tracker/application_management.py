"""Durable application register. Company tabs remain the status source of truth."""
from datetime import date,datetime,timezone,timedelta
from collections import Counter
from urllib.parse import urlsplit,urlunsplit,parse_qsl,urlencode
from . import sheet

HEADERS=["job_key","company","title","job_url","tracking_status","posting_status","first_recorded","application_date","interview_stage","next_interview_date","follow_up_date","application_notes","source_notes","days_since_application","follow_up_status"]
STAGES=["Not scheduled","Recruiter screen","Hiring manager","Technical interview","Coding assessment","System design","Final interview","Decision pending","Completed"]
TERMINAL={"rejected","accepted","withdrawn"}
FOLLOWUP_HEADERS=["company","title","tracking_status","interview_stage","application_date","days_since_application","follow_up_date","next_interview_date","action","job_url","job_key"]
STATS_HEADERS=["company","total_applications","applied","interview","offer","accepted","rejected","withdrawn","follow_ups_due","interviews_upcoming","dates_missing"]

def iso(value):
    try: return date.fromisoformat(str(value).strip())
    except (TypeError,ValueError): return None

def url_identity(value):
    try:
        u=urlsplit(value or "")
        if not u.hostname or u.scheme not in ("http","https"): return ""
        q=sorted((k,v) for k,v in parse_qsl(u.query,keep_blank_values=True) if not k.casefold().startswith("utm_") and k.casefold() not in {"source","ref","referrer","gh_src","trackingid"})
        return urlunsplit(("https",u.netloc.casefold(),u.path.rstrip("/"),urlencode(q),""))
    except ValueError: return ""

def derived(row,today):
    applied=iso(row.get("application_date"))
    follow=iso(row.get("follow_up_date"))
    status=row.get("tracking_status","").casefold()
    days=(today-applied).days if applied and applied<=today else ""
    if status in TERMINAL: label="Completed"
    elif follow: label="Overdue" if follow<today else "Due today" if follow==today else "Scheduled"
    elif applied and days!="" and days>=7 and status=="applied": label="Suggested follow-up"
    else: label="Not scheduled"
    return days,label

def merge(existing,sources,today):
    """Never replace manual fields or infer historical application dates."""
    bykey={r["job_key"]:r.copy() for r in existing if r.get("job_key")}
    byurl={(r.get("company","").casefold(),url_identity(r.get("job_url"))):k for k,r in bykey.items() if url_identity(r.get("job_url"))}
    for s in sources:
        if not sheet.is_applied(s) or not s.get("job_key"): continue
        key=s["job_key"]
        alias=(s.get("company","").casefold(),url_identity(s.get("job_url")))
        key=key if key in bykey else byurl.get(alias,key) if alias[1] else key
        if key not in bykey:
            bykey[key]={"job_key":key,"first_recorded":today.isoformat(),"application_date":"","interview_stage":"","next_interview_date":"","follow_up_date":"","application_notes":""}
        r=bykey[key]
        for field in ("company","title","job_url"):
            if s.get(field): r[field]=s[field]
        r["tracking_status"]=s["tracking_status"]
        r["posting_status"]=s.get("status","")
        if s.get("notes"): r["source_notes"]=s["notes"]
        if alias[1]: byurl[alias]=key
    for r in bykey.values():
        r["days_since_application"],r["follow_up_status"]=derived(r,today)
    return list(bykey.values())

def views(rows,today):
    follow=[]; stats={}
    for r in rows:
        company=r.get("company",""); status=r.get("tracking_status","").casefold()
        c=stats.setdefault(company,Counter()); c["total_applications"]+=1; c[status]+=1
        if not iso(r.get("application_date")): c["dates_missing"]+=1
        action=[]
        if status not in TERMINAL:
            label=r["follow_up_status"]
            if label in ("Overdue","Due today","Suggested follow-up"):
                action.append(label); c["follow_ups_due"]+=1
            interview=iso(r.get("next_interview_date"))
            if interview and interview>=today:
                c["interviews_upcoming"]+=1
                if interview<=today+timedelta(days=7): action.append("Interview within 7 days")
        if action:
            follow.append([company,r.get("title",""),r.get("tracking_status",""),r.get("interview_stage",""),r.get("application_date",""),r["days_since_application"],r.get("follow_up_date",""),r.get("next_interview_date",""),"; ".join(action),r.get("job_url",""),r["job_key"]])
    keys=STATS_HEADERS[1:]
    total=Counter()
    for c in stats.values(): total.update(c)
    return sorted(follow,key=lambda r:(r[6] or r[7] or "9999",r[0])),[["All companies"]+[total[k] for k in keys]]+[[name]+[c[k] for k in keys] for name,c in sorted(stats.items())]

def read(ws,headers):
    vals=ws.get_all_values()
    if not vals or vals[0]!=headers: raise ValueError(ws.title+" header mismatch")
    return [dict(zip(headers,r)) for r in vals[1:] if r]

def sync(sh):
    today=datetime.now(timezone.utc).date()
    tabs={w.title:w for w in sh.worksheets()}
    register=sheet._get_or_create(sh,"Application Tracker",HEADERS)
    existing=read(register,HEADERS)
    # Preserve existing row positions; update only automation-owned columns.
    if len({r.get("job_key") for r in existing})!=len(existing) or any(not r.get("job_key") for r in existing):
        raise ValueError("Application Tracker has duplicate or missing job keys; review before syncing")
    sources=[]
    if "Applied jobs" in tabs:
        sources+=read(tabs["Applied jobs"],sheet.APPLIED_HEADERS)
    company_tabs=[]
    for c in sheet.read_companies(tabs["Companies"]):
        ws=tabs.get(c["company"])
        if ws is None: continue
        vals=ws.get_all_values()
        if not vals or vals[0]!=sheet.COMPANY_JOB_HEADERS: continue
        company_tabs.append((ws,vals))
        sources.extend(dict(zip(vals[0],r)) for r in vals[1:] if r)
    rows=merge(existing,sources,today)
    oldkeys={r["job_key"] for r in existing}
    updates=[]
    for n,(old,r) in enumerate(zip(existing,rows),2):
        for cell_range,fields in ((f"B{n}:G{n}",HEADERS[1:7]),(f"M{n}:O{n}",HEADERS[12:15])):
            values=[r.get(k,"") for k in fields]
            if any(str(old.get(k,""))!=str(v) for k,v in zip(fields,values)):
                updates.append({"range":cell_range,"values":[values]})
    if updates: register.batch_update(updates,value_input_option="RAW")
    new=[r for r in rows if r["job_key"] not in oldkeys]
    if new: register.append_rows([sheet.dict_to_list(r,HEADERS) for r in new],value_input_option="RAW")
    # Suppress exact known URL aliases from application views without merging similar titles.
    known_keys={r["job_key"]:r for r in rows}
    known_urls={(r.get("company","").casefold(),url_identity(r.get("job_url"))):r for r in rows if url_identity(r.get("job_url"))}
    from gspread.utils import rowcol_to_a1
    status_col=sheet.COMPANY_JOB_HEADERS.index("tracking_status")+1
    for ws,vals in company_tabs:
        patches=[]
        for n,raw in enumerate(vals[1:],2):
            d=dict(zip(vals[0],raw))
            if not sheet.needs_application(d): continue
            match=known_keys.get(d.get("job_key")) or known_urls.get((d.get("company","").casefold(),url_identity(d.get("job_url"))))
            if match and d.get("tracking_status")!=match["tracking_status"]:
                patches.append({"range":rowcol_to_a1(n,status_col),"values":[[match["tracking_status"]]]})
        if patches: ws.batch_update(patches,value_input_option="RAW")
    follow,stats=views(rows,today)
    sheet.refresh_view(sh,"Application Follow-ups",FOLLOWUP_HEADERS,follow)
    sheet.refresh_view(sh,"Application Analytics",STATS_HEADERS,stats)
    # Presentation and dropdown setup are nonessential to successful data sync.
    from gspread.exceptions import APIError
    try:
        requests=[]
        for name,headers in (("Application Tracker",HEADERS),("Application Follow-ups",FOLLOWUP_HEADERS),("Application Analytics",STATS_HEADERS)):
            ws=sh.worksheet(name)
            requests.append({"updateSheetProperties":{"properties":{"sheetId":ws.id,"hidden":False,"gridProperties":{"frozenRowCount":1}},"fields":"hidden,gridProperties.frozenRowCount"}})
            requests.append({"repeatCell":{"range":{"sheetId":ws.id,"startRowIndex":0,"endRowIndex":1,"startColumnIndex":0,"endColumnIndex":len(headers)},"cell":{"userEnteredFormat":{"backgroundColor":{"red":.1,"green":.26,"blue":.23},"textFormat":{"bold":True,"foregroundColor":{"red":1,"green":1,"blue":1}},"wrapStrategy":"WRAP"}},"fields":"userEnteredFormat(backgroundColor,textFormat,wrapStrategy)"}})
        requests.append({"repeatCell":{"range":{"sheetId":register.id,"startRowIndex":1,"startColumnIndex":7,"endColumnIndex":12},"cell":{"userEnteredFormat":{"backgroundColor":{"red":.91,"green":.96,"blue":1}}},"fields":"userEnteredFormat.backgroundColor"}})
        requests.append({"setDataValidation":{"range":{"sheetId":register.id,"startRowIndex":1,"startColumnIndex":8,"endColumnIndex":9},"rule":{"condition":{"type":"ONE_OF_LIST","values":[{"userEnteredValue":s} for s in STAGES]},"strict":False,"showCustomUi":True}}})
        sh.batch_update({"requests":requests})
    except APIError as exc:
        if exc.response.status_code not in (429,500,502,503,504):
            raise
        print(f"::warning::Application Tracker formatting deferred (Sheets HTTP {exc.response.status_code}); data refresh completed",flush=True)
    print(f"Application management: {len(rows)} tracked, {len(new)} added, {len(follow)} follow-ups/interviews",flush=True)

if __name__=="__main__": sync(sheet.connect())
