"""Read-only action view; outreach history is manually maintained."""
from datetime import date
from . import sheet

def rank_job(row, now):
    try:
        age = (date.fromisoformat(now[:10])-date.fromisoformat(row.get("posted_date","")[:10])).days
    except ValueError:
        age = 999
    try:
        skill = float(row.get("resume_skill_match_pct",""))
    except (ValueError, TypeError):
        skill = None
    recency = 100 if 0 <= age <= 1 else 70 if 0 <= age <= 7 else 20
    score = round(.7*skill + .3*recency) if skill is not None else recency
    return (score, row)

def refresh_actions(sh, actions, now):
    headers = ["priority_score","score_basis","posted_date","company","title","location","experience","sponsorship","job_url","recruiter_name","linkedin_url","association","message_draft"]
    outreach_headers = ["job_key","company","recruiter_name","linkedin_url","status","contacted_date","follow_up_date","notes"]
    outreach = sheet._get_or_create(sh, "Outreach", outreach_headers)
    history = outreach.get_all_values()
    if history[0] != outreach_headers:
        raise ValueError("Outreach header mismatch")
    contacted = {r[0] for r in history[1:] if len(r)>4 and r[4] in ("Contacted","Replied","Referred")}
    tabs = {w.title:w for w in sh.worksheets()}
    cache = {}
    rows = []
    for score, job in sorted(actions, key=lambda x:x[0], reverse=True)[:200]:
        company = job["company"]
        if company not in cache:
            ws = tabs.get(company + " - Recruiters")
            cache[company] = ws.get_all_values()[1:] if ws else []
        people = [r for r in cache[company] if len(r)>=3 and r[0] and r[1]]
        person = next(iter(people), ["","",""])
        draft = (f"Hi {person[0].split()[0]}, I am interested in the {job['title']} role at {company}. "
                 f"Would you be open to sharing whether your team handles this opening, or pointing me to the relevant recruiter? "
                 f"{job.get('job_url','')} Thank you!") if person[0] and job["job_key"] not in contacted else ""
        rows.append([score,"Skills + recency" if job.get("resume_skill_match_pct","") != "" else "Recency only",
                     job.get("posted_date",""),company,job["title"],job.get("location",""),job.get("experience_required",""),job.get("sponsorship",""),job.get("job_url",""),
                     person[0],person[1],"Company candidate; vacancy unverified" if person[0] else "",draft])
    sheet.refresh_view(sh, "Today's Actions", headers, rows)
    due = [r[:8] for r in history[1:] if len(r)>6 and r[6] and r[6]<=now[:10] and r[4] not in ("Referred","Closed","Declined")]
    sheet.refresh_view(sh, "Follow ups", outreach_headers, due)
