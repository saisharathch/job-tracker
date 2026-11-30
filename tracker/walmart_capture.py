"""Import user-provided Walmart search responses; no network requests to Walmart.

Keep unverified candidates separate from eligible jobs. Never store session identifiers,
chat messages, content results, or credentials.
"""
import argparse
import json
import os
import re
from datetime import datetime, timezone
from .eligibility import EXCLUDED_TITLE

ID = re.compile(r"R-\d+", re.I)
ROLE = re.compile(r"\b(?:software|front[- ]?end|back[- ]?end|full[- ]?stack|application|web|ui|api|java|python|react|javascript)\b",re.I)
TAB = "Walmart candidates"
HEADERS = ["requisition_id","title","brand","location","salary_min_usd","salary_max_usd","posted_date","official_url","verification","last_imported_utc"]

def parse_response(doc):
    if doc.get("errors"):
        raise ValueError("GraphQL response contains errors")
    artifacts = [x["artifact"] for x in doc["data"]["jobSearchAssistant"]["tool_messages"]
                 if x.get("status")=="success" and isinstance(x.get("artifact"),dict)
                 and isinstance(x["artifact"].get("jobs"),list)]
    if len(artifacts)!=1:
        raise ValueError("Expected exactly one successful job-list artifact")
    a=artifacts[0]
    total, size, page = (a[k] for k in ("total_jobs","page_size","job_page_number"))
    if not all(type(x) is int for x in (total,size,page)) or total<0 or size<=0 or page<0:
        raise ValueError("Invalid pagination metadata")
    if len(a["jobs"])>size or (not a["jobs"] and page*size<total):
        raise ValueError("Unexpected page length")
    return a["jobs"], {"total":total,"page_size":size,"page":page,"pages":(total+size-1)//size}

def candidates(records):
    """Accept compact listing metadata or records extracted from a full response."""
    found={}
    stats={"received":0,"invalid":0,"seniority":0,"non_us":0,"other_role":0,"duplicates":0}
    for j in records:
        stats["received"]+=1
        if not isinstance(j,dict):
            stats["invalid"]+=1
            continue
        jid=str(j.get("job_id","")).upper()
        title=str(j.get("jobPostingTitle") or j.get("title") or "").strip()
        if not ID.fullmatch(jid) or not title:
            stats["invalid"]+=1
            continue
        if EXCLUDED_TITLE.search(title):
            stats["seniority"]+=1
            continue
        if j.get("country")!="US":
            stats["non_us"]+=1
            continue
        if not ROLE.search(title):
            stats["other_role"]+=1
            continue
        if jid in found:
            stats["duplicates"]+=1
            continue
        loc=", ".join(str(j[k]) for k in ("city","state","country") if j.get(k))
        date=""
        if isinstance(j.get("jobPostingStartDate"),(int,float)):
            try:
                date=datetime.fromtimestamp(j["jobPostingStartDate"]/1000,timezone.utc).date().isoformat()
            except (ValueError,OverflowError,OSError):
                pass
        def pay(k):
            v=j.get(k)
            return v if type(v) in (int,float) and 0<v<10000000 and j.get("payFrequency")=="Annual" else ""
        found[jid]=[jid,title,str(j.get("brand","")),loc,pay("minPay"),pay("maxPay"),date,
                    "https://careers.walmart.com/us/en/jobs/"+jid,"Pending experience and sponsorship verification"]
    stats["candidates"]=len(found)
    return found,stats

def decode(doc):
    if isinstance(doc,list):
        if all(isinstance(x,dict) and "data" in x for x in doc):
            records=[]; pages=[]
            for x in doc:
                rows,meta=parse_response(x); records.extend(rows); pages.append(meta)
            return records,pages
        return doc,[]
    rows,meta=parse_response(doc)
    return rows,[meta]

def publish(found):
    from . import sheet
    sh=sheet.connect()
    ws=sheet._get_or_create(sh,TAB,HEADERS)
    rows=ws.get_all_values()
    if not rows or rows[0]!=HEADERS:
        raise ValueError("Candidate sheet header mismatch")
    existing={r[0] for r in rows[1:] if r}
    # Do not copy over jobs already tracked in Walmart's main company tab.
    import gspread
    try:
        tracked=sh.worksheet("Walmart").get_all_values()
        if tracked:
            col=tracked[0].index("job_key")
            existing.update(r[col].rsplit(":",1)[-1].upper() for r in tracked[1:] if len(r)>col)
    except gspread.WorksheetNotFound:
        pass
    now=datetime.now(timezone.utc).isoformat()
    new=[row+[now] for jid,row in found.items() if jid not in existing]
    if new:
        ws.append_rows(new,value_input_option="RAW")
    print(f"Walmart candidates: {len(new)} appended, {len(found)-len(new)} already tracked; no eligible-job rows changed")

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--file")
    ap.add_argument("--publish",action="store_true")
    args=ap.parse_args()
    raw=open(args.file,encoding="utf-8").read() if args.file else os.environ["WALMART_CAPTURE"]
    records,pages=decode(json.loads(raw))
    found,stats=candidates(records)
    print("Walmart capture pages:",pages,"filters:",stats)
    if args.publish:
        publish(found)

if __name__=="__main__":
    main()
