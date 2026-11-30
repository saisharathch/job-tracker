"""Search-index-only Walmart discovery pilot. No Walmart HTTP requests or sheet writes."""
import argparse
import json
import os
import re
from urllib.parse import urlsplit
from pathlib import Path
import requests
from . import filters, eligibility

HOST="careers.walmart.com"
ROLE=re.compile(r"\b(?:software (?:engineer|developer)|(?:front[- ]?end|back[- ]?end|full[- ]?stack|web|application|ui|api)\s+(?:engineer|developer)|sde|swe)\b",re.I)
QUERIES=(
    '"Software Engineer III" Walmart careers',
    '"Senior Software Engineer" Walmart careers',
    'Walmart software engineer Bentonville Arkansas',
    'Walmart software engineer Sunnyvale California',
    'Walmart software engineer Dallas Texas Bellevue Washington',
    'Walmart frontend backend full stack software developer careers',
)
LOCATION=re.compile(r"(?:Primary Location|Job Location|Location)\s*[:\n]\s*([^\n|]{2,120})",re.I)
CLOSED=re.compile(r"\b(?:this (?:job|position|posting) (?:is |has been )?(?:closed|filled|no longer available)|job no longer available|job not found)\b",re.I)

def canonical(url):
    try:
        p=urlsplit(url or "")
    except ValueError:
        return ""
    m=re.fullmatch(r"/us/en/jobs/(R-\d+)/?",p.path,re.I)
    return "https://"+HOST+"/us/en/jobs/"+m[1].upper() if p.scheme=="https" and p.netloc==HOST and m else ""

def evaluate(item):
    url=canonical(item.get("url"))
    if not url:
        return None
    title=re.split(r"\s+[|–—-]\s+",str(item.get("title") or ""),maxsplit=1)[0].strip()
    excerpt=str(item.get("content") or "")
    loc_match=LOCATION.search(excerpt)
    location=loc_match[1].strip() if loc_match else ""
    status="Pending: indexed excerpt only; current opening and full description unverified"
    reason=eligibility.reason(title,excerpt)
    if eligibility.EXCLUDED_TITLE.search(title):
        status="Excluded: seniority"
    elif not ROLE.search(title):
        status="Pending: title not confirmed"
    elif CLOSED.search(excerpt):
        status="Excluded: index indicates closed"
    elif filters.no_sponsorship(excerpt):
        status="Excluded: explicit no sponsorship in index"
    elif reason:
        status="Excluded: experience exceeds 8 years in index"
    elif location and not filters.location_ok(location):
        status="Excluded: non-US location in index"
    elif not filters.confirmed_us(location):
        status="Pending: US location not confirmed"
    elif any(n>8 for n,_ in eligibility.requirements(excerpt)):
        status="Pending: ambiguous experience requirements"
    return {"requisition_id":url.rsplit("/",1)[1],"title":title,"location_evidence":location,
            "official_url":url,"sponsorship_evidence":filters.sponsorship_status(excerpt),
            "status":status,"source":"Tavily indexed excerpt; not live verified"}

def collect(results):
    grouped={}
    for item in results:
        row=evaluate(item)
        if not row:
            continue
        key=row["requisition_id"]
        # Retain stronger exclusion evidence rather than letting duplicates erase it.
        old=grouped.get(key)
        if old is None or (row["status"].startswith("Excluded") and not old["status"].startswith("Excluded")) or (not old["status"].startswith("Excluded") and not row["status"].startswith("Excluded") and row["location_evidence"] and not old["location_evidence"]):
            grouped[key]=row
    return sorted(grouped.values(),key=lambda x:x["requisition_id"])

def search(key, query):
    res=requests.post("https://api.tavily.com/search",
        headers={"Authorization":"Bearer "+key},
        json={"query":query,"include_domains":[HOST],"search_depth":"basic",
              "max_results":20,"include_answer":False,"include_raw_content":False,
              "auto_parameters":False},timeout=30,allow_redirects=False)
    if res.status_code!=200:
        raise RuntimeError(f"Tavily HTTP {res.status_code}; stopped without retry")
    return res.json().get("results",[])

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--output",default="walmart-pilot.json")
    args=ap.parse_args()
    key=os.environ.get("TAVILY_API_KEY","")
    if not key:
        raise SystemExit("TAVILY_API_KEY missing; no requests made")
    results=[]; completed=0; error=""
    for query in QUERIES:
        try:
            results.extend(search(key,query))
            completed+=1
        except Exception as exc:
            error=str(exc) if isinstance(exc,RuntimeError) else type(exc).__name__
            print("Search stopped:",error)
            break
    rows=collect(results)
    summary={"queries_completed":completed,"queries_planned":len(QUERIES),
             "raw_results":len(results),"unique_official_requisitions":len(rows),
             "pending":sum(x["status"].startswith("Pending") for x in rows),
             "excluded":sum(x["status"].startswith("Excluded") for x in rows),
             "live_verified":0,"error":error,"coverage":"Partial search index; never a full board snapshot"}
    Path(args.output).write_text(json.dumps({"summary":summary,"jobs":rows},indent=2),encoding="utf-8")
    print(json.dumps(summary,indent=2))
    if error:
        raise SystemExit(1)

if __name__=="__main__":
    main()
