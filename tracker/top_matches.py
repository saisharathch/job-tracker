"""Rank eligible current jobs using private optional resume settings."""
import os,re
from datetime import datetime,timezone,date
from . import sheet,eligibility,posting_freshness
OLD_HEADERS=["rank","match_score","score_basis","company","title","posted_date","age_days","verification_status","location","role_type","experience_required","sponsorship","tech_stack","skill_match_pct","matched_skills","missing_skills","job_url","job_key"]
HEADERS=OLD_HEADERS+["salary","employment_type"]
from .skills import tokens, skill_match, role_key
def rank(row,today,skills,years=None,roles=(),domains=()):
    if not posting_freshness.available(row,today) or eligibility.stored_reason(row): return None
    if row.get("sponsorship")=="Not available": return None
    age=(today-date.fromisoformat(row["posted_date"].strip())).days
    match,matched,missing=skill_match(row.get("tech_stack"),skills)
    components=[(10,100*(29-age)/29,"recency")]
    if match is not None: components.append((40,match,"skills"))
    # Stored experience snippets may lack required/preferred context; only use explicitly indexed minimums.
    exp=row.get("experience_required","")
    if years is not None and re.fullmatch(r"\d+ years \(indexed\)",exp):
        minimum=int(exp.split()[0])
        components.append((25,100 if years>=minimum else 0,"experience estimate"))
    role=role_key(row.get("role_type",""))
    if roles and role: components.append((20,100 if role in {role_key(r) for r in roles} else 0,"role"))
    # Domain is not inferred from employer name or title alone.
    score=round(sum(w*v for w,v,_ in components)/sum(w for w,_,_ in components)) if match is not None else None
    basis=", ".join(k for _,_,k in components) if score is not None else "Unscored: resume skills or job stack unavailable"
    return [score if score is not None else "",basis,row.get("company",""),row.get("title",""),row["posted_date"],age,row["status"],row.get("location",""),row.get("role_type",""),exp,row.get("sponsorship",""),row.get("tech_stack",""),match if match is not None else "",", ".join(sorted(matched)),", ".join(sorted(missing)),row.get("job_url",""),row.get("job_key",""),row.get("salary",""),row.get("employment_type","")]
def build(rows,today,skills,years=None,roles=()):
    ranked=[]; seen=set()
    for row in rows:
        key=row.get("job_key")
        if not key or key in seen: continue
        item=rank(row,today,skills,years,roles)
        if item is not None: ranked.append(item); seen.add(key)
    ranked.sort(key=lambda r:(r[6]!="Active",r[0]=="",-(r[0] if r[0]!="" else 0),r[5],r[2],r[3]))
    return [[i]+r for i,r in enumerate(ranked,1)]
def run():
    sh=sheet.connect(); today=datetime.now(timezone.utc).date()
    skills=tokens(os.getenv("RESUME_SKILLS",""))
    try: years=float(os.getenv("RESUME_YEARS",""))
    except ValueError: years=None
    roles=tokens(os.getenv("RESUME_ROLES",""))
    tabs={w.title:w for w in sh.worksheets()}
    rows=[]
    for c in sheet.read_companies(tabs["Companies"]):
        if not c["enabled"] or c["company"] not in tabs: continue
        vals=tabs[c["company"]].get_all_values()
        if not vals or not sheet.company_headers(vals[0]): continue
        rows.extend(dict(zip(vals[0],r)) for r in vals[1:])
    result=build(rows,today,skills,years,roles)
    ws=sheet._get_or_create(sh,"Top Matches",HEADERS)
    sheet.append_report_headers(ws, OLD_HEADERS, HEADERS)
    sheet.refresh_view(sh,"Top Matches",HEADERS,result)
    ws=sh.worksheet("Top Matches")
    ws.show(); ws.freeze(rows=1)
    ws.format("A1:T1",{"backgroundColor":{"red":.1,"green":.26,"blue":.23},"textFormat":{"bold":True,"foregroundColor":{"red":1,"green":1,"blue":1}},"wrapStrategy":"WRAP"})
    home=tabs["Home"]
    # Link is outside existing checkbox and metric columns.
    if home.col_count<11: home.resize(cols=11)
    home.update([[f'=HYPERLINK("#gid={ws.id}","Top Matches")']],"K1",value_input_option="USER_ENTERED")
    print(f"Top Matches: {len(result)} eligible rows; {sum(r[1]!='' for r in result)} scored; resume skills configured={bool(skills)}",flush=True)
if __name__=="__main__": run()
