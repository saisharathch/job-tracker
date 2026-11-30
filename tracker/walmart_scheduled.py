"""Scheduled index discovery. Only writes its own cache and candidate worksheets."""
import os
import json
from datetime import datetime, timezone
from . import sheet
from .tavily_budget import Budget
from .walmart_phase2 import QUERIES, EXTRA, group, evaluate, search

CACHE_HEADERS=["official_url","last_discovered","last_enriched","evidence_json"]
VIEW_HEADERS=["requisition_id","title","location_evidence","experience_years_evidence","sponsorship","tech_stack_evidence","official_url","status","last_discovered","last_enriched"]
TTL=7*86400
DISCOVERY_PER_RUN=2
ENRICH_PER_RUN=2

def due(value,now):
    return not value or now-float(value)>=TTL

def select_enrichment(cache,now,tracked):
    return sorted((u for u,v in cache.items() if u.rsplit("/",1)[-1] not in tracked
                   and due(v[1],now) and not evaluate(u,v[2])["exclusion_reason"]),
                  key=lambda u:(float(cache[u][1] or 0),u))[:ENRICH_PER_RUN]

def merge(old,new):
    # Retain distinct excerpts, bounded well below Sheets' per-cell limit.
    items={}
    for x in old+new:
        v={"url":str(x.get("url",""))[:500],"title":str(x.get("title",""))[:500],"content":str(x.get("content",""))[:2400]}
        items[(v["title"],v["content"])]=v
    return list(items.values())[-6:]

def run():
    import gspread
    sh=sheet.connect()
    key=os.getenv("TAVILY_API_KEY","")
    company=next((c for c in sheet.read_companies(sh.worksheet("Companies")) if c["company"].casefold()=="walmart" and c["enabled"]),None)
    if not company:
        print("Walmart disabled; skipped")
        return
    ws=sheet._get_or_create(sh,"Walmart index cache",CACHE_HEADERS)
    view=sheet._get_or_create(sh,"Walmart indexed candidates",VIEW_HEADERS)
    rows=ws.get_all_values()
    if rows[0]!=CACHE_HEADERS or view.row_values(1)!=VIEW_HEADERS:
        raise ValueError("Walmart index headers mismatch")
    cache={r[0]:[r[1],r[2],json.loads(r[3])] for r in rows[1:] if len(r)>=4}
    tracked=set()
    for name in ("Walmart","Applied jobs"):
        try:
            vals=sh.worksheet(name).get_all_values()
        except gspread.WorksheetNotFound:
            continue
        if vals and "job_key" in vals[0]:
            col=vals[0].index("job_key")
            status_col=vals[0].index("status") if "status" in vals[0] else -1
            tracked.update(r[col].rsplit(":",1)[-1].upper() for r in vals[1:] if len(r)>col and (name!="Walmart" or status_col<0 or len(r)<=status_col or r[status_col]!="Pending verification"))
    now=datetime.now(timezone.utc).timestamp()
    budget=None
    queries=QUERIES+EXTRA
    # Rotate across all queries using the UTC six-hour slot.
    start=(int(now//21600)*DISCOVERY_PER_RUN)%len(queries)
    attempts=0; error=""
    def request(q):
        nonlocal attempts
        if not key or budget is None or not budget.reserve():
            return None
        attempts+=1
        return search(key,q)
    try:
        budget=Budget(sh) if key else None
        for i in range(DISCOVERY_PER_RUN):
            result=request(queries[(start+i)%len(queries)])
            if result is None: break
            for url,entries in group(result).items():
                v=cache.setdefault(url,["","",[]])
                v[0]=str(now); v[2]=merge(v[2],entries)
        for url in select_enrichment(cache,now,tracked):
            jid=url.rsplit("/",1)[-1]
            result=request(f'Walmart careers "{jid}" minimum qualifications primary location visa sponsorship software engineer')
            if result is None: break
            v=cache[url]
            v[1]=str(now)
            v[2]=merge(v[2],group(result).get(url,[]))
    except Exception as exc:
        error=type(exc).__name__
        if isinstance(exc,RuntimeError) and str(exc).startswith("Tavily HTTP "):
            error=str(exc)
    output=[]; data=[]
    for url,v in sorted(cache.items()):
        data.append([url,v[0],v[1],json.dumps(v[2],ensure_ascii=False)])
        row=evaluate(url,v[2],bool(v[1]))
        if row["exclusion_reason"] or row["requisition_id"] in tracked:
            continue
        output.append([row["requisition_id"],row["title"],row["location_evidence"],
            ", ".join(map(str,row["experience_years_evidence"])),row["sponsorship"],
            ", ".join(row["tech_stack_evidence"]),url,row["status"],
            datetime.fromtimestamp(float(v[0]),timezone.utc).isoformat(),
            datetime.fromtimestamp(float(v[1]),timezone.utc).isoformat() if v[1] else ""])
    # Cache never shrinks; update before view. The view is generated, not a tracking worksheet.
    if len(data)+1>ws.row_count: ws.resize(rows=len(data)+100)
    ws.update([CACHE_HEADERS]+data,"A1",value_input_option="RAW")
    from .walmart_publish import publish
    publish(sh,cache,company["board_token"],datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M"))
    sheet.refresh_view(sh,"Walmart indexed candidates",VIEW_HEADERS,output)
    ws.hide()
    print(f"Walmart index: attempts={attempts}, cache={len(cache)}, unverified_candidates={len(output)}, monthly_reserved={budget.used if budget else 0}, error={error or 'none'}")
    if error: raise RuntimeError("Walmart index search stopped: "+error)

if __name__=="__main__":
    run()
