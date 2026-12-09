"""Read-only diagnostic views; never modify source application records."""
from collections import Counter
from datetime import date, datetime, timezone
from . import posting_dates

AUDIT_HEADERS=["run_utc","company","ats","collection_status","unique_fetched","duplicate_rows","matched","excluded","recent_matched","unknown_date_matched","older_matched","official_total","coverage_note","error"]
EXCLUSION_HEADERS=["run_utc","company","job_key","title","location","reason","job_url"]
REVIEW_HEADERS=["company","title","location","source","sponsorship","experience_required","tech_stack","status","first_seen","job_url","job_key","review_reason"]

def date_state(value,today):
    d=posting_dates.exact(value,today)
    if not d: return "unknown"
    return "recent" if (today-date.fromisoformat(d)).days<30 else "older"

def build(companies,jobs,matched,reasons,complete,errors,now,today):
    grouped={}
    duplicates=Counter()
    for job in jobs:
        group=grouped.setdefault(job.company,{})
        if job.key in group: duplicates[job.company]+=1
        group[job.key]=job
    audit=[]; exclusions=[]
    for c in companies:
        name=c["company"]; group=grouped.get(name,{})
        ats=c["ats_type"]
        error="; ".join(e for e in errors if e.startswith(name+":") or (name=="Walmart" and e.startswith("Walmart collection:")))
        counts=Counter(date_state(matched[k].get("posted_date"),today) for k in group if k in matched)
        n=sum(counts.values())
        status="Error / partial" if error else "Separate indexed stage" if ats=="indexed" else "Collected" if group else "No records returned"
        coverage="Adapter marked complete; not independent website reconciliation" if name in complete else "Partial or unconfirmed coverage"
        if ats=="indexed": coverage="Not measured in direct collection stage"
        audit.append([now,name,ats,status,len(group),duplicates[name],n,len(group)-n,counts["recent"],counts["unknown"],counts["older"],"",coverage,error[:500]])
        for k,j in group.items():
            if k not in matched:
                exclusions.append([now,name,k,j.title,j.location,reasons.get(k,"Not matched; reason unavailable"),j.url])
    return audit,exclusions

def publish_collection(sh,companies,jobs,matched,reasons,complete,errors,now):
    from . import sheet
    audit,excluded=build(companies,jobs,matched,reasons,complete,errors,now,datetime.now(timezone.utc).date())
    sheet.refresh_view(sh,"Discovery Audit",AUDIT_HEADERS,audit)
    sheet.refresh_view(sh,"Discovery Exclusions",EXCLUSION_HEADERS,excluded)
    print(f"Discovery audit: {len(audit)} companies, {len(excluded)} excluded requisitions",flush=True)

def review_rows(rows,today):
    seen=set(); result=[]
    for row in rows:
        key=row.get("job_key")
        if not key or key in seen: continue
        if row.get("status") not in ("Active","Pending verification"): continue
        if str(row.get("tracking_status","")).strip().casefold() not in ("","new","interested"): continue
        if date_state(row.get("posted_date"),today)!="unknown": continue
        from .eligibility import stored_reason
        if stored_reason(row) or row.get("sponsorship")=="Not available": continue
        seen.add(key)
        result.append([row.get(h,"") for h in REVIEW_HEADERS[:-1]]+["Posting date missing or invalid; confirm official listing"])
    return sorted(result,key=lambda r:(r[0],r[1],r[10]))

def run():
    from . import sheet
    sh=sheet.connect()
    tabs={w.title:w for w in sh.worksheets()}
    rows=[]
    for c in sheet.read_companies(tabs["Companies"]):
        if not c["enabled"] or c["company"] not in tabs: continue
        values=tabs[c["company"]].get_all_values()
        if not values or not sheet.company_headers(values[0]): continue
        rows.extend(dict(zip(values[0],r)) for r in values[1:])
    result=review_rows(rows,datetime.now(timezone.utc).date())
    sheet.refresh_view(sh,"Unknown Posting Date",REVIEW_HEADERS,result)
    print(f"Unknown Posting Date: {len(result)} review candidates",flush=True)

if __name__=="__main__": run()
