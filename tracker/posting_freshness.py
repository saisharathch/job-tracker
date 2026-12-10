"""Final scheduled posting-age policy. Never deletes jobs or manual tracking data."""
from datetime import date,datetime,timezone
from . import sheet
from .listing_urls import walmart_verified

MAX_AGE_DAYS=30
OPEN={"Active","Pending verification"}

def recent(value,today):
    try:
        posted=date.fromisoformat(str(value).strip())
    except (TypeError,ValueError):
        return False
    return 0<=(today-posted).days<MAX_AGE_DAYS

def walmart_current(row,today):
    if row.get("company") != "Walmart":
        return True
    if not walmart_verified(row):
        return False
    try:
        observed=datetime.strptime(row.get("last_seen",""),"%Y-%m-%d %H:%M").date()
        return 0 <= (today-observed).days <= 1
    except (ValueError,TypeError):
        return False

def available(row,today):
    return (row.get("status") in OPEN and sheet.needs_application(row)
            and recent(row.get("posted_date"),today) and walmart_current(row,today))

def counts(values,today):
    rows=[dict(zip(values[0],r)) for r in values[1:]] if values else []
    eligible=[r for r in rows if available(r,today)]
    return (len(eligible),sum(r.get("first_seen","")[:10]==today.isoformat() for r in eligible),
            sum(r.get("status")=="Pending verification" and recent(r.get("posted_date"),today) and sheet.needs_application(r) for r in rows))

def apply_filter(sh,ws,headers=None):
    headers=ws.row_values(1) if headers is None else headers
    if not sheet.company_headers(headers): raise ValueError('Company header mismatch')
    formula='=IFERROR(AND($A2<>"",IF(ISNUMBER($A2),$A2,DATEVALUE($A2))<=TODAY(),IF(ISNUMBER($A2),$A2,DATEVALUE($A2))>TODAY()-30),FALSE)'
    specs=[
        {"columnIndex":0,"filterCriteria":{"condition":{"type":"CUSTOM_FORMULA","values":[{"userEnteredValue":formula}]}}},
        {"columnIndex":headers.index("status"),"filterCriteria":{"hiddenValues":["Excluded","Closed"]}},
        {"columnIndex":headers.index("tracking_status"),"filterCriteria":{"hiddenValues":["Applied","Interview","Offer","Rejected","Accepted","Withdrawn","Ignore"]}}
    ]
    sh.batch_update({"requests":[{"setBasicFilter":{"filter":{"range":{"sheetId":ws.id,"startRowIndex":0,"startColumnIndex":0,"endColumnIndex":len(headers)},"filterSpecs":specs}}}]})

def run():
    sh=sheet.connect()
    today=datetime.now(timezone.utc).date()
    tabs={w.title:w for w in sh.worksheets()}
    home=tabs["Home"]
    home_values=home.get_all_values()
    headers=home_values[0]
    required=["Company","Open jobs","New this run / indexed today","Pending verification","Discovery status"]
    if not all(h in headers for h in required): raise ValueError("Home header mismatch")
    from gspread.utils import rowcol_to_a1
    updates=[]; total=0; all_recent=[]; review_candidates=[]; read_names=set()
    for n,values in enumerate(home_values[1:],2):
        if not values: continue
        name=values[0]
        ws=tabs.get(name)
        if ws is None: continue
        vals=ws.get_all_values()
        if not vals or not sheet.company_headers(vals[0]): raise ValueError(name+" header mismatch")
        read_names.add(name)
        count,new,pending=counts(vals,today)
        apply_filter(sh,ws,vals[0])
        total+=count
        for raw in vals[1:]:
            row=dict(zip(vals[0],raw))
            review_candidates.append(row)
            if available(row,today): all_recent.append(row)
        fields={"Open jobs":count,"New this run / indexed today":new,"Pending verification":pending}
        status_idx=headers.index("Discovery status")
        old_status=values[status_idx] if len(values)>status_idx else ""
        if not old_status.startswith("Discovery issue") and old_status!="Awaiting discovery":
            fields["Discovery status"]="Jobs available" if count else "Awaiting employer verification" if name=="Walmart" and pending else "No jobs posted in last 30 days"
        for label,value in fields.items():
            updates.append({"range":rowcol_to_a1(n,headers.index(label)+1),"values":[[value]]})
    if updates: home.batch_update(updates,value_input_option="RAW")
    # Refresh generated views only; application history and outreach are untouched.
    for name in ("Today's Actions","Recent jobs"):
        if name not in tabs: continue
        ws=tabs[name]; vals=ws.get_all_values()
        if not vals or "posted_date" not in vals[0]: continue
        idx=vals[0].index("posted_date")
        rows=[r for r in vals[1:] if len(r)>idx and recent(r[idx],today)]
        sheet.refresh_view(sh,name,vals[0],rows)
    from .discovery_audit import review_rows, REVIEW_HEADERS
    review=review_rows(review_candidates,today)
    sheet.refresh_view(sh,"Unknown Posting Date",REVIEW_HEADERS,review)
    from .company_directory import publish as publish_directory
    publish_directory(sh,tabs,review_candidates,read_names)
    print(f"Unknown Posting Date: {len(review)} review candidates",flush=True)
    print(f"Posting freshness: maximum age={MAX_AGE_DAYS-1} days, available={total}, companies={len(updates)//3} (approx)",flush=True)

if __name__=="__main__": run()

