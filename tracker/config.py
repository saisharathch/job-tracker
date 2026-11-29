"""Central settings. Edit this file to tune what gets kept."""
import os

SHEET_ID = os.environ.get("SHEET_ID", "")

# Matching thresholds
MIN_SCORE = 2              # JD score needed for Tier 1 and Tier 3
TIER3_NEEDS_STRONG = True  # Tier 3 (JD-only) needs at least one strong tech term

# Closing logic: a job missing from its source this many runs in a row -> Closed
CLOSE_AFTER_MISSED_RUNS = 2

# Location: keep US jobs only. Plain "Remote" / unknown places are kept; clearly foreign ones are dropped.
US_ONLY = True

# Drop jobs whose description says visa / immigration sponsorship is not provided
EXCLUDE_NO_SPONSORSHIP = True

TRACKING_STATUSES = ["New", "Interested", "Applied", "Interview", "Offer", "Rejected", "Ignore"]

# Jobs sheet columns. The first 20 are owned by the script; the last 2 are yours.
HEADERS = [
    "job_key", "company", "title", "role_type", "seniority", "tech_stack",
    "match_tier", "match_score", "match_reason", "location", "remote", "salary",
    "posted_date", "job_url", "source", "first_seen", "last_seen", "status",
    "missing_runs", "sponsorship",
    "tracking_status", "notes",
]
SCRAPER_COLS = HEADERS[:20]
MANUAL_COLS = HEADERS[20:]

COMPANY_HEADERS = ["company", "careers_url", "ats_type", "board_token", "enabled"]
LOG_HEADERS = ["run_at_utc", "companies_ok", "companies_failed", "jobs_fetched",
               "jobs_matched", "new", "still_active", "closed", "errors",
               "excluded_non_us", "excluded_no_sponsorship", "duplicates_skipped"]

# Sample rows seeded into a brand-new Companies tab (replace with your own)
SEED_COMPANIES = [["Chewy", "https://careers.chewy.com/us/en/c/technology-jobs/", "chewy", "chewy", "TRUE"]]
PILOT_COMPANY = "Chewy"


# ---- Aggregators (via Apify; needs APIFY_TOKEN) ---------------------------------------
AGGREGATOR_SOURCES = ["indeed", "hiringcafe"]
SEARCH_QUERIES = ["software engineer", "frontend developer", "backend developer", "full stack developer"]

INDEED_ACTOR = "valig~indeed-jobs-scraper"
INDEED_LIMIT_PER_QUERY = 150        # results per search query
INDEED_DAYS = "3"                   # allowed: "1", "3", "7", "14"

HIRINGCAFE_ACTOR = "parsebird~hiring-cafe-scraper"
HIRINGCAFE_MAX_ITEMS = 200          # total per run. Costs about $0.003 per job
HIRINGCAFE_DAYS = 2

# Aggregator rows can't be "missing from a board", so they close when not seen for this many days
STALE_DAYS = 21

# ---- Custom career pages ---------------------------------------------------------------
MAX_DETAIL_PAGES = 200              # job pages fetched per custom careers site per run
