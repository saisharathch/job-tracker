"""Reviewed private-source replacements. No public approval or key rewriting.

Evidence checked 2026-12-25:
https://www.upgrade.com/careers/ -> https://jobs.ashbyhq.com/upgrade
(two regional Greenhouse links remain but showed zero results).
https://www.coursera.org/about -> https://careers.coursera.com/homepage
-> https://careers.coursera.com/jobs/search/careers (adapter unverified).
"""
from urllib.parse import urlsplit

from .board_integrity import complete_board

UPGRADE_URL = "https://jobs.ashbyhq.com/upgrade"
COURSERA_URL = "https://careers.coursera.com/jobs/search/careers"


def identity(company, ats, token):
    return ((company or "").strip().casefold(), (ats or "").strip().casefold(),
            (token or "").strip().casefold())


def replacement(company, ats, token):
    if identity(company, ats, token) == ("upgrade", "greenhouse", "upgrade"):
        return ("ashby", "upgrade", UPGRADE_URL)
    return None


def migrate(company_row, fetch):
    """Fetch and validate before changing even the in-memory configuration."""
    target = replacement(company_row["company"], company_row["ats_type"], company_row["board_token"])
    if not target:
        return None
    ats, token, url = target
    jobs = fetch(ats, token, company_row["company"])
    if not complete_board(jobs):
        raise ValueError("Upgrade Ashby replacement incomplete or empty; legacy source retained")
    keys = set()
    for job in jobs:
        parsed = urlsplit(job.url)
        if (identity(job.company, job.ats, job.token) != ("upgrade", ats, token)
                or not job.id or not job.title or parsed.scheme != "https"
                or parsed.netloc != "jobs.ashbyhq.com"
                or not parsed.path.startswith("/upgrade/")
                or job.key in keys):
            raise ValueError("Upgrade Ashby replacement identity unconfirmed; legacy source retained")
        keys.add(job.key)
    company_row.update(ats_type=ats, board_token=token, careers_url=url)
    return jobs


def retired_prefixes(company, ats, token):
    """A new provider cannot prove that old-provider requisitions closed."""
    if identity(company, ats, token) == ("upgrade", "ashby", "upgrade"):
        return ("greenhouse:upgrade:",)
    return ()


def failure_message(exc):
    """Classify permanent-looking errors without logging response payloads."""
    status = getattr(getattr(exc, "response", None), "status_code", None)
    if status in (404, 410):
        return f"Board HTTP {status}; verify official career source or migration"
    if status in (401, 403):
        return f"Board HTTP {status}; access denied, review source permissions"
    if status == 429:
        return "Board HTTP 429; rate limited, retry later"
    return type(exc).__name__

def migration_conflict(row, companies):
    """Never claim a replacement token already registered to another row."""
    target = replacement(row["company"], row["ats_type"], row["board_token"])
    if not target:
        return False
    ats, token, _ = target
    return any(other["row"] != row["row"] and (
        other["company"].strip().casefold() == row["company"].strip().casefold()
        or (other["ats_type"], other["board_token"].casefold()) == (ats, token)
    ) for other in companies)
