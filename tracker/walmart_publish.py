"""Publish indexed candidates without claiming live verification."""
import re
from . import posting_dates
from . import sheet, workday, eligibility, filters
from .walmart_phase2 import ROLE, NON_TARGET, evaluate, canonical

PENDING="Pending verification"

def requisition(row):
    key=str(row.get("job_key","")).rsplit(":",1)[-1].upper()
    if re.fullmatch(r"R-\d+",key):
        return key
    url=canonical(row.get("job_url"))
    return url.rsplit("/",1)[-1] if url else ""

def plan(existing, cache, token, now, applied_ids=()):
    by_id={requisition(row):(n,row) for n,row in existing if requisition(row)}
    updates=[]; appends=[]
    for url,v in sorted(cache.items()):
        if not canonical(url):
            continue
        c=evaluate(url,v[2],bool(v[1]))
        jid=c["requisition_id"]
        old=by_id.get(jid)
        if old and old[1].get("status")!=PENDING:
            continue
        if jid in applied_ids and not old:
            continue
        title=c["title"]
        if c["exclusion_reason"] or not ROLE.search(title) or NON_TARGET.search(title) or eligibility.EXCLUDED_TITLE.search(title):
            if old:
                updates.append((old[0],{**old[1],"status":"Excluded"}))
            continue
        # Unknown location and experience are explicitly flagged, not asserted eligible.
        loc=c["location_evidence"]
        if loc and (filters.FOREIGN.search(loc) or not filters.confirmed_us(loc)):
            continue
        years=c["experience_years_evidence"]
        if any(n>8 for n in years):
            if old:
                updates.append((old[0],{**old[1],"status":"Excluded"}))
            continue
        row={"job_key":"workday:"+workday.token_for(token)+":"+jid,
             "company":"Walmart","title":title,"location":loc or "US location unconfirmed",
             "tech_stack":", ".join(c["tech_stack_evidence"]),
             "experience_required":", ".join(map(str,years))+" years (indexed)" if years else "Not confirmed",
             "sponsorship":c["sponsorship"],"job_url":url,"source":"tavily-index",
             "status":PENDING,"match_reason":"Indexed evidence only; check official posting, location, experience and sponsorship before applying",
             "first_seen":now,"last_seen":now,"missing_runs":0,"tracking_status":"New","notes":""}
        row["posted_date"]=posting_dates.indexed(v[2])
        if old:
            n,prior=old
            row.update(job_key=prior["job_key"],first_seen=prior.get("first_seen") or now,
                       tracking_status=prior.get("tracking_status",""),notes=prior.get("notes",""))
            row["posted_date"]=posting_dates.preserve(prior.get("posted_date"),row["posted_date"])
            updates.append((n,row))
        else:
            appends.append(row)
    return updates,appends

def publish(sh,cache,token,now):
    import gspread
    ws=sheet.company_tab(sh,"Walmart")
    def read():
        return [(i,dict(zip(sheet.COMPANY_JOB_HEADERS,r+[""]*len(sheet.COMPANY_JOB_HEADERS)))) for i,r in enumerate(ws.get_all_values()[1:],2)]
    existing=read()
    applied=set()
    try:
        rows=sh.worksheet("Applied jobs").get_all_values()
        if rows:
            for r in rows[1:]:
                d=dict(zip(rows[0],r))
                if d.get("company","").casefold()=="walmart":
                    applied.add(requisition(d))
    except gspread.WorksheetNotFound:
        pass
    updates,appends=plan(existing,cache,token,now,applied)
    sheet.apply_changes(ws,updates,appends,sheet.COMPANY_JOB_HEADERS)
    sheet.filter_unapplied(sh,ws)
    actual=read()
    pending=sum(r.get("status")==PENDING for _,r in actual)
    expected={r["job_key"] for r in appends}
    if not expected.issubset({r.get("job_key") for _,r in actual}):
        raise RuntimeError("Walmart publication read-back failed")
    print(f"Walmart tab publication: new={len(appends)}, updated={len(updates)}, pending_total={pending}, readback=OK",flush=True)
    return pending
