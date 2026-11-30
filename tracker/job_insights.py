"""Extractive job insights from existing evidence, without extra web or AI calls."""
import re
from datetime import datetime,timezone
from . import sheet,top_matches
CACHE_HEADERS=["job_key","company","job_url","collected_utc","description"]
HEADERS=["rank","company","title","match_score","posted_date","verification_status","evidence_quality","responsibilities","qualifications","experience","sponsorship","matched_skills","skills_to_review","application_focus","job_url","job_key"]
ACTION=re.compile(r"^(?:you\s+will\s+)?(?:design|develop|build|implement|maintain|deliver|collaborate|own|create|optimize|improve|write|lead|support|architect|work|contribute|drive|ensure|partner|debug|deploy|test)\b",re.I)
QUAL=re.compile(r"\b(?:years? of|years? experience|experience (?:with|in|developing)|proficiency|proficient|knowledge of|familiarity|degree|qualifications|expertise|hands-on)\b",re.I)
def excerpts(text):
    parts=re.split(r"\n+|(?<=[.!?])\s+|[•●▪]",text or "")
    return [re.sub(r"\s+"," ",p).strip(" -–\t")[:350] for p in parts if 20<=len(p.strip())<=1000]
def extract(text):
    lines=excerpts(text)
    responsibilities=list(dict.fromkeys(p for p in lines if ACTION.search(p)))[:3]
    qualifications=list(dict.fromkeys(p for p in lines if QUAL.search(p)))[:3]
    return " | ".join(responsibilities)," | ".join(qualifications)
def capture(sh,jobs,current,now):
    """Keep only currently matched jobs; never store applicant information."""
    ws=sheet._get_or_create(sh,"JD evidence cache",CACHE_HEADERS)
    old=ws.get_all_values()
    if not old or old[0]!=CACHE_HEADERS: raise ValueError("JD evidence cache header mismatch")
    rows={r[0]:r for r in old[1:] if len(r)>=5}
    for j in jobs:
        if j.key in current and j.description:
            rows[j.key]=[j.key,j.company,j.url,now,j.description[:16000]]
    # Bound retained evidence and prefer most recently collected.
    values=sorted(rows.values(),key=lambda r:r[3],reverse=True)[:1500]
    if len(values)+1>ws.row_count: ws.resize(rows=len(values)+100)
    ws.update([CACHE_HEADERS]+values,"A1",value_input_option="RAW")
    if len(old)>len(values)+1: ws.batch_clear([f"A{len(values)+2}:E{len(old)}"])
    ws.hide()
def evidence_for(row,direct,verified):
    key=row.get("job_key",""); url=row.get("job_url","")
    d=direct.get(key)
    v=verified.get(key)
    if d and d.get("job_url")==url and d.get("company")==row.get("company"):
        return "ATS description (last collected "+d.get("collected_utc","")[:10]+")",d.get("description","")
    if v and v.get("official_url")==url and v.get("company")==row.get("company") and v.get("outcome","").startswith("Description verified"):
        return "Official page description; availability unconfirmed",v.get("evidence","")
    return "Job metadata only; full JD unavailable",""
def insight(row,direct,verified):
    quality,text=evidence_for(row,direct,verified)
    responsibilities,qualifications=extract(text)
    matched=row.get("matched_skills","")
    missing=row.get("missing_skills","")
    focus=("Emphasize relevant experience with "+matched+". " if matched else "Review the JD against your resume. ")
    if missing: focus+="Review these detected skill gaps: "+missing+". "
    if row.get("sponsorship") in ("","Not specified"): focus+="Confirm sponsorship. "
    if row.get("verification_status")!="Active": focus+="Confirm the posting is accepting applications. "
    if not text: focus+="Read the official JD before applying."
    return [row.get("rank",""),row.get("company",""),row.get("title",""),row.get("match_score",""),row.get("posted_date",""),row.get("verification_status",""),quality,responsibilities or "Not established from available evidence",qualifications or "Not established from available evidence",row.get("experience_required") or "Not specified",row.get("sponsorship") or "Not specified",matched,missing,focus.strip(),row.get("job_url",""),row.get("job_key","")]
def read_map(tabs,name):
    if name not in tabs:return {}
    vals=tabs[name].get_all_values()
    return {r[0]:dict(zip(vals[0],r)) for r in vals[1:] if r and r[0]} if vals else {}
def run():
    sh=sheet.connect(); tabs={w.title:w for w in sh.worksheets()}
    vals=tabs["Top Matches"].get_all_values()
    if not vals or vals[0]!=top_matches.HEADERS: raise ValueError("Top Matches header mismatch")
    direct=read_map(tabs,"JD evidence cache")
    verified=read_map(tabs,"Job verification")
    rows=[insight(dict(zip(vals[0],r)),direct,verified) for r in vals[1:] if r]
    sheet.refresh_view(sh,"Job Insights",HEADERS,rows)
    ws=sh.worksheet("Job Insights"); ws.show()
    ws.format("A1:P1",{"backgroundColor":{"red":.1,"green":.26,"blue":.23},"textFormat":{"bold":True,"foregroundColor":{"red":1,"green":1,"blue":1}},"wrapStrategy":"WRAP"})
    ws.freeze(rows=1)
    if rows: ws.format(f"H2:N{len(rows)+1}",{"wrapStrategy":"WRAP","verticalAlignment":"TOP"})
    # Link on Top Matches, outside its generated table; do not alter Home headers.
    top=tabs["Top Matches"]
    # Link in a separate sheet tab is sufficient; keep Top Matches header exact.
    print(f"Job Insights: {len(rows)} rows; {sum('metadata only' not in r[6] for r in rows)} with description evidence",flush=True)
if __name__=="__main__": run()
