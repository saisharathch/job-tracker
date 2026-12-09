"""Daily digest of newly discovered, eligible jobs, using existing ranked evidence."""
from datetime import datetime,timezone,timedelta
from zoneinfo import ZoneInfo
from . import sheet,top_matches,posting_freshness,eligibility
from .listing_urls import safe_listing
HEADERS=["digest_date","priority","match_score","company","title","posted_date","first_discovered","verification_status","location","experience","sponsorship","matched_skills","skills_to_review","job_url","job_key"]
def build(ranked,sources,now):
    tz=ZoneInfo("America/Chicago")
    local_day=now.astimezone(tz).date()
    cutoff=now-timedelta(hours=24)
    out=[]; seen=set()
    for job in ranked:
        key=job.get("job_key")
        row=sources.get(key)
        if not row or key in seen or not posting_freshness.available(row,now.date()) or eligibility.stored_reason(row): continue
        if not safe_listing(row.get("job_url")) or row.get("job_url")!=job.get("job_url") or row.get("company")!=job.get("company"): continue
        if row.get("sponsorship")=="Not available": continue
        try:
            stamp=datetime.fromisoformat(row.get("first_seen","").replace("Z","+00:00"))
            if stamp.tzinfo is None: stamp=stamp.replace(tzinfo=timezone.utc)
        except (ValueError,TypeError): continue
        if not cutoff<=stamp<=now: continue
        seen.add(key)
        try: score=float(job.get("match_score",""))
        except (ValueError,TypeError): score=None
        priority="High match" if score is not None and score>=80 else "Review" if score is not None else "Unscored"
        out.append([local_day.isoformat(),priority,job.get("match_score",""),job.get("company",""),job.get("title",""),job.get("posted_date",""),stamp.astimezone(tz).strftime("%Y-%m-%d %H:%M"),job.get("verification_status",""),job.get("location",""),job.get("experience_required",""),job.get("sponsorship",""),job.get("matched_skills",""),job.get("missing_skills",""),job.get("job_url",""),key])
    return out
def run():
    sh=sheet.connect(); now=datetime.now(timezone.utc)
    tabs={w.title:w for w in sh.worksheets()}
    vals=tabs["Top Matches"].get_all_values()
    if not vals or vals[0]!=top_matches.HEADERS: raise ValueError("Top Matches header mismatch")
    ranked=[dict(zip(vals[0],r)) for r in vals[1:] if r]
    sources={}
    # Read only employers represented in the ranked view.
    names=sorted({r.get("company") for r in ranked if r.get("company")})
    for company,vals in sheet.company_values(sh,tabs,names):
        for raw in vals[1:]:
            r=dict(zip(vals[0],raw))
            if r.get("job_key"): sources[r["job_key"]]=r
    rows=build(ranked,sources,now)
    sheet.refresh_view(sh,"Daily Job Digest",HEADERS,rows)
    ws=sh.worksheet("Daily Job Digest"); ws.show(); ws.freeze(rows=1)
    ws.format("A1:O1",{"backgroundColor":{"red":.1,"green":.26,"blue":.23},"textFormat":{"bold":True,"foregroundColor":{"red":1,"green":1,"blue":1}},"wrapStrategy":"WRAP"})
    # Put navigation below K1 rather than extend Home header validation.
    home=tabs["Home"]
    if home.col_count<11: home.resize(cols=11)
    home.update([[f'=HYPERLINK("#gid={ws.id}","Daily Job Digest")']],"K2",value_input_option="USER_ENTERED")
    print(f"Daily digest: {len(rows)} newly discovered eligible jobs; {sum(r[1]=='High match' for r in rows)} high matches",flush=True)
if __name__=="__main__": run()

