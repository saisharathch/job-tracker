"""Google Sheets I/O plus the pure upsert/diff planner (testable without Google)."""
import json
import os
from datetime import datetime

from . import config
from .config import HEADERS, SCRAPER_COLS


# ---------- pure logic ----------------------------------------------------------
def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def _stale(last_seen, now, days):
    try:
        fmt = "%Y-%m-%d %H:%M"
        return (datetime.strptime(now, fmt) - datetime.strptime(last_seen, fmt)).days >= days
    except (TypeError, ValueError):
        return False


def row_to_dict(values):
    values = list(values) + [""] * (len(HEADERS) - len(values))
    return dict(zip(HEADERS, values))


def dict_to_list(d, cols):
    return [d.get(c, "") for c in cols]


def plan_changes(existing_rows, current, fetched_companies, now, close_after=None):
    """
    existing_rows: list of (sheet_row_number, dict) already in the Jobs tab
    current:       {job_key: dict} jobs matched in this run
    fetched_companies: companies whose fetch succeeded (only these can have jobs closed)
    Returns (updates, appends, stats). Updates only touch scraper-owned columns.
    """
    close_after = close_after or config.CLOSE_AFTER_MISSED_RUNS
    existing = {r["job_key"]: (n, r) for n, r in existing_rows if r.get("job_key")}
    updates, appends = [], []
    stats = {"new": 0, "still_active": 0, "closed": 0}

    for key, job in current.items():
        if key in existing:
            n, old = existing[key]
            row = {**job, "first_seen": old.get("first_seen") or now, "last_seen": now,
                   "status": "Active", "missing_runs": 0}
            updates.append((n, row))
            stats["still_active"] += 1
        else:
            row = {**job, "first_seen": now, "last_seen": now, "status": "Active",
                   "missing_runs": 0, "tracking_status": "New", "notes": ""}
            appends.append(row)
            stats["new"] += 1

    for key, (n, old) in existing.items():
        if key in current or old.get("status") == "Closed":
            continue
        if old.get("source") in config.AGGREGATOR_SOURCES:      # aggregator rows close by age only
            if _stale(old.get("last_seen"), now, config.STALE_DAYS):
                updates.append((n, {**old, "status": "Closed"}))
                stats["closed"] += 1
            continue
        if old.get("company") not in fetched_companies:
            continue
        missing = _int(old.get("missing_runs")) + 1
        row = {**old, "missing_runs": missing}
        if missing >= close_after:
            row["status"] = "Closed"
            stats["closed"] += 1
        updates.append((n, row))
    return updates, appends, stats


# ---------- Google Sheets I/O ---------------------------------------------------
def connect():
    import gspread
    info = json.loads(os.environ["GOOGLE_CREDENTIALS"])
    gc = gspread.service_account_from_dict(info)
    return gc.open_by_key(config.SHEET_ID)


def _get_or_create(sh, title, headers, seed=None):
    import gspread
    try:
        return sh.worksheet(title)
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=title, rows=1000, cols=max(len(headers), 10))
        ws.update([headers] + (seed or []), "A1", value_input_option="RAW")
        ws.freeze(rows=1)
        ws.format(f"A1:{chr(64 + len(headers))}1", {"textFormat": {"bold": True}})
        return ws


COMPANY_JOB_HEADERS = ["posted_date"] + [h for h in HEADERS if h != "posted_date"]


def ensure_tabs(sh):
    import gspread
    try:
        legacy = sh.worksheet("Jobs")
        if legacy.row_values(1) != HEADERS:
            raise ValueError("Legacy Jobs header mismatch; migration stopped")
    except gspread.WorksheetNotFound:
        legacy = None
    companies = _get_or_create(sh, "Companies", config.COMPANY_HEADERS, config.SEED_COMPANIES)
    log = _get_or_create(sh, "Run log", config.LOG_HEADERS)
    return legacy, companies, log


def company_tab(sh, name):
    import re
    import gspread
    if not name or len(name) > 100 or re.search(r"[:\\/?*\[\]]", name) or name.casefold() in {"jobs", "companies", "run log"}:
        raise ValueError(f"Invalid or reserved company tab name: {name!r}")
    try:
        ws = sh.worksheet(name)
    except gspread.WorksheetNotFound:
        ws = _get_or_create(sh, name, COMPANY_JOB_HEADERS)
        col = COMPANY_JOB_HEADERS.index("tracking_status")
        sh.batch_update({"requests": [{"setDataValidation": {
            "range": {"sheetId": ws.id, "startRowIndex": 1,
                      "startColumnIndex": col, "endColumnIndex": col + 1},
            "rule": {"condition": {"type": "ONE_OF_LIST",
                                   "values": [{"userEnteredValue": v} for v in config.TRACKING_STATUSES]},
                     "showCustomUi": True, "strict": False}}}]})
        ws.set_basic_filter()
    if ws.row_values(1) != COMPANY_JOB_HEADERS:
        raise ValueError(f"Header mismatch in {name}; no rows overwritten")
    return ws


def update_company_tabs(sh, legacy, companies, current, now):
    old_rows = read_jobs(legacy) if legacy is not None else []
    names = {}
    for name in [c["company"] for c in companies] + [row["company"] for _, row in old_rows if row.get("job_key")]:
        if name.casefold() in names and names[name.casefold()] != name:
            raise ValueError("Company names must have consistent capitalization")
        names[name.casefold()] = name
    stats = {"new": 0, "still_active": 0, "closed": 0}
    for name in names.values():
        ws = company_tab(sh, name)
        def read_company_rows():
            return [(i, dict(zip(COMPANY_JOB_HEADERS, list(v) + [""] * len(COMPANY_JOB_HEADERS))))
                    for i, v in enumerate(ws.get_all_values()[1:], start=2)]
        existing = read_company_rows()
        keys = {row.get("job_key") for _, row in existing}
        seeds = []
        for _, row in old_rows:
            if row["company"].casefold() == name.casefold() and row.get("job_key") and row["job_key"] not in keys:
                seeds.append(row)
                keys.add(row["job_key"])
        if seeds:
            apply_changes(ws, [], seeds, COMPANY_JOB_HEADERS)
            existing = read_company_rows()
        matches = {k: v for k, v in current.items() if v["company"].casefold() == name.casefold()}
        updates, appends, counts = plan_changes(existing, matches, set(), now)
        apply_changes(ws, updates, appends, COMPANY_JOB_HEADERS)
        if existing or appends:
            ws.sort((1, "des"), range=f"A2:V{max(2, len(existing) + len(appends) + 1)}")
        for key in stats:
            stats[key] += counts[key]
    return stats


def read_companies(ws):
    rows = ws.get_all_values()[1:]
    out = []
    for i, r in enumerate(rows, start=2):
        r = r + [""] * 5
        if not r[0].strip() and not r[1].strip():
            continue
        out.append({"row": i, "company": r[0].strip(), "careers_url": r[1].strip(),
                    "ats_type": r[2].strip().lower(), "board_token": r[3].strip(),
                    "enabled": r[4].strip().upper() != "FALSE"})
    return out


def read_jobs(ws):
    vals = ws.get_all_values()[1:]
    return [(i, row_to_dict(v)) for i, v in enumerate(vals, start=2)]


def apply_changes(ws, updates, appends, headers=HEADERS):
    scraper_cols = [h for h in headers if h in SCRAPER_COLS]
    from gspread.utils import rowcol_to_a1
    last = rowcol_to_a1(1, len(scraper_cols))[:-1]          # column letter of last scraper col
    data = [{"range": f"A{n}:{last}{n}", "values": [dict_to_list(row, scraper_cols)]}
            for n, row in updates]
    for i in range(0, len(data), 500):
        ws.batch_update(data[i:i + 500], value_input_option="RAW")
    if appends:
        ws.append_rows([dict_to_list(r, headers) for r in appends], value_input_option="RAW")
