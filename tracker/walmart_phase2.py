"""Phase 2: bounded search-index enrichment, never direct career-site requests."""
import argparse
import json
import os
import re
from pathlib import Path
from . import eligibility, filters
from .walmart_tavily import canonical, ROLE, CLOSED, QUERIES, search

EXTRA = (
    'Walmart "Software Engineer II" careers',
    'Walmart "Software Engineer III" Bellevue Washington',
    'Walmart "Senior Software Engineer" Hoboken New Jersey',
    'Walmart "Software Engineer" Reston Virginia',
    'Walmart "Software Engineer" Denver Colorado',
    'Walmart "Software Developer" careers United States',
    'Walmart "Frontend Engineer" careers',
    'Walmart "Backend Engineer" careers',
)
NON_TARGET = re.compile(r"\b(?:intern(?:ship)?|data engineer|data scientist|machine learning engineer|quality assurance|qa engineer|test engineer|architect|product manager|technical program manager)\b",re.I)
LOCATION = re.compile(r"\b(?:Primary Location|Job Location|Location)\s*[:\n]\s*([^\n|;]{2,140})",re.I)
USA = re.compile(r"^\s*\((?:USA|US|U\.S\.)\)",re.I)
TECH = ("Java","Spring Boot","Python","React","TypeScript","JavaScript","Node.js","Angular","Kafka","SQL","Kubernetes","Docker","AWS","Azure","GCP","GraphQL","Go",".NET")
MAX_SEARCHES=24

def title_of(item):
    return re.split(r"\s+[|–—-]\s+",str(item.get("title") or ""),maxsplit=1)[0].strip()

def group(items):
    out={}
    for item in items:
        if not isinstance(item,dict):
            continue
        url=canonical(item.get("url"))
        if url:
            out.setdefault(url,[]).append(item)
    return out

def evaluate(url, items, enriched=False):
    titles=list(dict.fromkeys(title_of(x) for x in items if title_of(x)))
    title=next((t for t in titles if ROLE.search(t)),titles[0] if titles else "")
    excerpts=list(dict.fromkeys(str(x.get("content") or "") for x in items))
    locations=[m[1].strip() for text in excerpts for m in LOCATION.finditer(text)]
    us=[loc for loc in locations if filters.confirmed_us(loc) and not filters.FOREIGN.search(loc)]
    foreign=[loc for loc in locations if filters.FOREIGN.search(loc)]
    usa_title=any(USA.search(t) for t in titles)
    location=us[0] if us else ("United States (title marker)" if usa_title else "")
    years=sorted({n for text in excerpts for n,_ in eligibility.requirements(text)})
    sponsorship="Not specified"
    if any(filters.no_sponsorship(text) for text in excerpts):
        sponsorship="Not available"
    elif any(filters.sponsorship_status(text)=="Available (stated)" for text in excerpts):
        sponsorship="Available (stated)"
    reason=""
    if any(eligibility.EXCLUDED_TITLE.search(t) for t in titles):
        reason="Excluded seniority"
    elif any(NON_TARGET.search(t) for t in titles):
        reason="Excluded non-target role"
    elif any(CLOSED.search(text) for text in excerpts):
        reason="Index indicates closed"
    elif any(eligibility.clearance_required(t) for t in excerpts):
        reason="Security clearance mentioned"
    elif sponsorship=="Not available":
        reason="Explicit no sponsorship"
    elif foreign and not location:
        reason="Non-US location evidence"
    elif years and min(years)>8:
        reason="Experience evidence exceeds 8 years"
    elif not ROLE.search(title):
        status="Pending title verification"
    if reason:
        status="Excluded (indexed evidence)"
    elif not ROLE.search(title):
        status="Pending title verification"
    elif not location or foreign:
        status="Pending location verification"
    elif not years or max(years)>8:
        status="Pending experience verification"
    else:
        status="Preliminary match; full description and active status unverified"
    combined="\n".join(excerpts)
    tech=[t for t in TECH if re.search(r"(?<![\w])"+re.escape(t)+r"(?![\w])",combined,re.I)]
    return {"requisition_id":url.rsplit("/",1)[1],"official_url":url,"title":title,
            "location_evidence":location,"sponsorship":sponsorship,"experience_years_evidence":years,
            "tech_stack_evidence":tech,"status":status,"exclusion_reason":reason,
            "index_hits":len(items),"enrichment_attempted":enriched,
            "live_verified":False,"full_description_verified":False}

def run(key, discovery_budget=12, enrichment_budget=12, offset=0, searcher=search):
    if not 1<=discovery_budget<=len(QUERIES+EXTRA) or not 0<=enrichment_budget or discovery_budget+enrichment_budget>MAX_SEARCHES or offset<0:
        raise ValueError("Invalid search budget or offset")
    items=[]; attempts=0; completed=0; error=""; attempted=set()
    def request(query):
        nonlocal attempts,completed
        attempts+=1
        result=searcher(key,query)
        if not isinstance(result,list):
            raise ValueError("Invalid Tavily response")
        completed+=1
        return result
    try:
        for query in (QUERIES+EXTRA)[:discovery_budget]:
            items.extend(request(query))
        groups=group(items)
        candidates=[url for url,entries in sorted(groups.items()) if not evaluate(url,entries)["exclusion_reason"]]
        for url in candidates[offset:offset+enrichment_budget]:
            attempted.add(url)
            jid=url.rsplit("/",1)[1]
            result=request(f'Walmart careers "{jid}" minimum qualifications primary location visa sponsorship software engineer')
            # Never mix evidence from another requisition.
            items.extend(x for x in result if isinstance(x,dict) and canonical(x.get("url"))==url)
    except Exception as exc:
        error=type(exc).__name__
        if isinstance(exc,RuntimeError) and re.fullmatch(r"Tavily HTTP \d+; stopped without retry",str(exc)):
            error=str(exc)
    rows=[evaluate(url,entries,url in attempted) for url,entries in sorted(group(items).items())]
    summary={"searches_attempted":attempts,"searches_completed":completed,"search_cap":MAX_SEARCHES,
             "unique_official_requisitions":len(rows),"enrichment_attempted":len(attempted),
             "preliminary_matches":sum(r["status"].startswith("Preliminary") for r in rows),
             "pending":sum(r["status"].startswith("Pending") for r in rows),
             "excluded":sum(bool(r["exclusion_reason"]) for r in rows),
             "live_verified":0,"error":error,"enrichment_offset":offset,
             "coverage":"Partial indexed excerpts; no current availability or complete description guarantee"}
    return {"summary":summary,"jobs":rows}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--discovery",type=int,default=12)
    ap.add_argument("--enrichment",type=int,default=12)
    ap.add_argument("--offset",type=int,default=0)
    ap.add_argument("--output",default="walmart-phase2.json")
    args=ap.parse_args()
    key=os.getenv("TAVILY_API_KEY")
    if not key:
        raise SystemExit("TAVILY_API_KEY missing")
    report=run(key,args.discovery,args.enrichment,args.offset)
    Path(args.output).write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report["summary"],indent=2))
    if report["summary"]["error"]:
        raise SystemExit(1)

if __name__=="__main__":
    main()
