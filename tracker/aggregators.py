"""Indeed + Hiring.cafe via Apify actors (managed scraping; no direct scraping of these sites).
Field names below were verified against live actor output."""
import os

import requests

from . import config
from .adapters import Job, clean_html

APIFY = "https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items"


def dig(item, path):
    """Read 'a.b' from nested dicts, or from flattened 'a.b' keys."""
    if path in item:
        return item[path]
    cur = item
    for p in path.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(p)
    return cur


def _money(lo, hi, cur, unit):
    if not lo and not hi:
        return ""
    sym = {"USD": "$"}.get((cur or "").upper(), (cur or "") + " ")
    amt = "-".join(f"{sym}{v:,.0f}" for v in (lo, hi) if v)
    return f"{amt}/{(unit or '').lower()}" if unit else amt


def normalize_indeed(it):
    jid = it.get("key")
    if not jid:
        return None
    loc = ", ".join(x for x in (dig(it, "location.city"), dig(it, "location.admin1Code"),
                                dig(it, "location.countryCode")) if x)
    desc = dig(it, "description.text") or clean_html(dig(it, "description.html"))
    company = dig(it, "employer.name") or dig(it, "parentEmployer.name") or "Unknown (Indeed)"
    salary = _money(dig(it, "baseSalary.min"), dig(it, "baseSalary.max"),
                    dig(it, "baseSalary.currencyCode"), dig(it, "baseSalary.unitOfWork"))
    title = it.get("title", "")
    return Job("indeed", "us", company, str(jid), title, loc, "", salary,
               (it.get("datePublished") or "")[:10], it.get("url") or it.get("jobUrl") or "",
               desc or "", "remote" in (loc + " " + title).lower())


def normalize_hiringcafe(it):
    src = str(it.get("source", ""))
    if it.get("isExpired") or not it.get("applyUrl") or src.startswith("hiring_cafe_pin"):
        return None
    places = (it.get("workplaceCities") or it.get("workplaceStates") or it.get("workplaceCountries") or [])
    loc = places[0] if places else ""
    return Job("hiringcafe", "cafe", it.get("companyName") or "Unknown", str(it["id"]), it.get("title", ""),
               loc, it.get("category") or "",
               _money(it.get("salaryMin"), it.get("salaryMax"), it.get("salaryCurrency"),
                      it.get("salaryFrequency")),
               "", it["applyUrl"], clean_html(it.get("description") or ""),
               (it.get("workplaceType") or "").lower() == "remote")


def _run_actor(actor, payload, token):
    r = requests.post(APIFY.format(actor=actor), json=payload, timeout=330,
                      headers={"Authorization": f"Bearer {token}"})
    r.raise_for_status()
    return r.json()


def fetch_all():
    """Returns (jobs, errors). Skips quietly if APIFY_TOKEN is not set."""
    token = os.environ.get("APIFY_TOKEN")
    if not token:
        return [], ["aggregators skipped: APIFY_TOKEN not set"]
    jobs, errors = [], []
    for q in config.SEARCH_QUERIES:                               # Indeed
        try:
            items = _run_actor(config.INDEED_ACTOR, {
                "country": "us", "title": q, "location": "United States",
                "limit": config.INDEED_LIMIT_PER_QUERY, "datePosted": config.INDEED_DAYS}, token)
            jobs += [j for j in map(normalize_indeed, items) if j]
        except Exception as e:
            errors.append(f"indeed '{q}': {e}")
    try:                                                          # Hiring.cafe
        items = _run_actor(config.HIRINGCAFE_ACTOR, {
            "searchQueries": config.SEARCH_QUERIES, "locations": ["United States"],
            "maxItems": config.HIRINGCAFE_MAX_ITEMS,
            "dateFetchedPastNDays": config.HIRINGCAFE_DAYS}, token)
        jobs += [j for j in map(normalize_hiringcafe, items) if j]
    except Exception as e:
        errors.append(f"hiringcafe: {e}")
    return jobs, errors
