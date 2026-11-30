"""Promote independently reviewed listings, never search snippets alone."""
import re
from datetime import datetime, timezone
from . import sheet, filters, eligibility, workday
from .adapters import Job
from .matcher import find_salary
from .walmart_phase2 import ROLE, NON_TARGET, canonical

HEADERS=["official_url","title","location","full_description","posted_date","active_confirmed","verified_at_utc"]
TAB="Walmart verified input"

def candidate_ids(sh):
    import gspread
    try:
        rows=sh.worksheet("Walmart indexed candidates").get_all_values()
    except gspread.WorksheetNotFound:
        return set()
    if not rows or "requisition_id" not in rows[0]:
        return set()
    col=rows[0].index("requisition_id")
    return {r[col].upper() for r in rows[1:] if len(r)>col and re.fullmatch(r"R-\d+",r[col],re.I)}

def parse_review(row, token, now):
    d=dict(zip(HEADERS,row))
    url=canonical(d.get("official_url"))
    title=d.get("title","")
    loc=d.get("location","")
    desc=d.get("full_description","")
    if not url or d.get("active_confirmed","").strip().upper()!="TRUE":
        return None
    try:
        at=datetime.fromisoformat(d.get("verified_at_utc","").replace("Z","+00:00"))
        if at.tzinfo is None or not 0<=(now-at).total_seconds()<=86400:
            return None
    except (ValueError,TypeError):
        return None
    if not ROLE.search(title) or NON_TARGET.search(title) or eligibility.reason(title,desc):
        return None
    if not filters.confirmed_us(loc) or filters.FOREIGN.search(loc) or filters.no_sponsorship(desc):
        return None
    if len(desc.strip())<200 or not eligibility.REQUIRED.search(desc):
        return None
    # Ambiguous required experience needs human resolution, not an automatic pass.
    if any(n>8 for n,_ in eligibility.requirements(desc)):
        return None
    posted=d.get("posted_date","")
    try:
        datetime.strptime(posted,"%Y-%m-%d")
    except ValueError:
        posted=""
    return Job("workday",workday.token_for(token),"Walmart",url.rsplit("/",1)[-1],title,loc,"",find_salary(desc),posted,url,desc,"remote" in loc.lower())

def verified_rows(sh,token):
    ws=sheet._get_or_create(sh,TAB,HEADERS)
    rows=ws.get_all_values()
    if not rows or rows[0]!=HEADERS:
        raise ValueError("Walmart verified input header mismatch")
    now=datetime.now(timezone.utc)
    jobs={}
    for row in rows[1:]:
        j=parse_review(row,token,now)
        if j:
            jobs[j.key]=j
    return list(jobs.values())
