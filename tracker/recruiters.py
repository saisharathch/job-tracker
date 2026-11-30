"""Public professional profile discovery through opt-in Tavily Search API."""
import os
import re
import html
from urllib.parse import urlparse
from datetime import datetime, timezone
import requests

HEADERS = ["recruiter_name", "linkedin_url", "designation", "verification_status", "last_found_utc"]

def canonical(url):
    p = urlparse(url or "")
    if p.scheme != "https" or not (p.hostname == "linkedin.com" or (p.hostname or "").endswith(".linkedin.com")):
        return ""
    m = re.fullmatch(r"/in/([A-Za-z0-9_%.-]+)/?", p.path)
    return "https://www.linkedin.com/in/" + m[1] if m else ""

def parse_results(company, results):
    seen = set()
    out = []
    for item in results:
        url = canonical(item.get("url"))
        title = html.unescape(re.sub(r"<[^>]*>", "", item.get("title") or ""))
        desc = html.unescape(re.sub(r"<[^>]*>", "", item.get("content") or item.get("description") or ""))
        parts = re.split(r"\s+[-–—|]\s+", title)
        name = parts[0].strip()
        evidence = " ".join(parts[1:]) + " " + desc
        role = re.search(r"\b(?:senior\s+|lead\s+|staff\s+)?(?:technical recruiter|engineering recruiter|technical talent acquisition|engineering talent acquisition|talent acquisition partner|technical recruiting)\b", evidence, re.I)
        if not url or url.casefold() in seen or not role or not re.search(r"(?<!\w)" + re.escape(company) + r"(?!\w)", evidence, re.I):
            continue
        if not re.fullmatch(r"[\w .’'-]{3,100}", name) or len(name.split()) < 2:
            continue
        seen.add(url.casefold())
        out.append([name, url, role.group(0), "Public search candidate; current employer and vacancy not verified", datetime.now(timezone.utc).strftime("%Y-%m-%d")])
    return out[:5]

def discover(company, key):
    response = requests.post("https://api.tavily.com/search",
        headers={"Authorization": "Bearer " + key},
        json={"query": company + " technical recruiter engineering talent acquisition LinkedIn profile",
              "include_domains": ["linkedin.com"], "search_depth": "basic",
              "max_results": 20, "include_answer": False, "include_raw_content": False,
              "auto_parameters": False}, timeout=30)
    response.raise_for_status()
    return parse_results(company, response.json().get("results", []))

def run():
    import gspread
    from . import sheet
    sh = sheet.connect()
    companies = sheet.read_companies(sh.worksheet("Companies"))
    key = os.getenv("TAVILY_API_KEY", "")
    errors = 0
    from datetime import timedelta
    try:
        log = sh.worksheet("Recruiter log")
    except gspread.WorksheetNotFound:
        log = sh.add_worksheet(title="Recruiter log", rows=1000, cols=3)
        log.update([["company", "last_search_utc", "candidates"]], "A1", value_input_option="RAW")
    last = {r[0]: r[1] for r in log.get_all_values()[1:] if len(r) >= 2}
    today = datetime.now(timezone.utc).date()
    budget = 0
    from .tavily_budget import Budget
    shared = Budget(sh) if key else None
    stopped = False
    for company in dict.fromkeys(c["company"] for c in companies if c["enabled"] and c["company"]):
        title = company + " - Recruiters"
        try:
            try:
                ws = sh.worksheet(title)
            except gspread.WorksheetNotFound:
                ws = sh.add_worksheet(title=title, rows=100, cols=len(HEADERS))
                ws.update([HEADERS], "A1", value_input_option="RAW")
                ws.freeze(rows=1)
            if ws.row_values(1) != HEADERS:
                raise ValueError("Unexpected recruiter headers")
            if not key:
                continue
            if last.get(company) and (today - datetime.fromisoformat(last[company]).date()).days < 7:
                continue
            if stopped or budget >= 5 or not shared.reserve():
                continue
            budget += 1
            rows = ws.get_all_values()[1:]
            existing = {canonical(row[1]).casefold(): i for i,row in enumerate(rows, 2) if len(row)>1 and canonical(row[1])}
            found = discover(company, key)
            new = []
            for row in found:
                idx = existing.get(row[1].casefold())
                if idx:
                    ws.update([[row[4]]], f"E{idx}", value_input_option="RAW")
                else:
                    new.append(row)
            if new:
                ws.append_rows(new, value_input_option="RAW")
            log.append_row([company, today.isoformat(), len(found)], value_input_option="RAW")
            print(f"{company}: {len(found)} candidates, {len(new)} new")
        except Exception as exc:
            errors += 1
            stopped = True  # do not continue requests after a provider or budget failure
            print(f"{company}: recruiter discovery failed ({type(exc).__name__})")
    if not key:
        print("Recruiter tabs prepared; TAVILY_API_KEY missing, search skipped.")
    if errors:
        raise RuntimeError(f"{errors} recruiter company updates failed")

if __name__ == "__main__":
    run()
