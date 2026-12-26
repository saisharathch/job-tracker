"""Google Sheets I/O plus the pure upsert/diff planner (testable without Google)."""
import json
import os
from datetime import datetime

from . import config
from .config import HEADERS, SCRAPER_COLS
from .listing_urls import walmart_official_url, walmart_verified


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


def plan_changes(existing_rows, current, fetched_companies, now, close_after=None, *, retired_prefixes=()):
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
        # Workday alone does not establish a working Walmart Careers page.
        status = "Active"
        if job.get("company") == "Walmart" and not walmart_verified({**job, "status": "Active"}):
            status = "Pending verification"
            prior = existing.get(key, (None, {}))[1]
            if (walmart_verified(prior) and prior.get("company") == "Walmart"
                    and walmart_official_url(job) == prior.get("job_url")):
                # Maintain the confirmed URL without renewing its verification time.
                job = {**job, "job_url": prior["job_url"]}
                status = "Active"
        if key in existing:
            n, old = existing[key]
            row = {**job, "first_seen": old.get("first_seen") or now, "last_seen": now,
                   "status": status, "missing_runs": 0}
            if status == "Active" and job.get("company") == "Walmart" and current[key].get("job_url") != job.get("job_url"):
                row["last_seen"] = old.get("last_seen", "")
            updates.append((n, row))
            stats["still_active"] += 1
        else:
            row = {**job, "first_seen": now, "last_seen": now, "status": status,
                   "missing_runs": 0, "tracking_status": "New", "notes": ""}
            appends.append(row)
            stats["new"] += 1

    for key, (n, old) in existing.items():
        if key in current or old.get("status") in ("Closed", "Excluded"):
            continue
        if old.get("source") in config.AGGREGATOR_SOURCES:      # aggregator rows close by age only
            if _stale(old.get("last_seen"), now, config.STALE_DAYS):
                updates.append((n, {**old, "status": "Closed"}))
                stats["closed"] += 1
            continue
        if old.get("company") not in fetched_companies:
            continue
        if retired_prefixes and key.startswith(retired_prefixes):
            # Preserve identity, application history and last observation. The new
            # provider cannot establish the status of a legacy requisition.
            if old.get("status") == "Active":
                updates.append((n, {**old, "status": "Pending verification"}))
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
    from .quota import QuotaHTTPClient
    gc = gspread.service_account_from_dict(info, http_client=QuotaHTTPClient)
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


OLD_COMPANY_HEADERS = ["posted_date"] + [h for h in HEADERS if h != "posted_date"]
EXTRA_HEADERS = ["experience_required", "resume_skill_match_pct", "missing_resume_skills"]
PRE_EMPLOYMENT_HEADERS = OLD_COMPANY_HEADERS[:20] + EXTRA_HEADERS + OLD_COMPANY_HEADERS[20:]
COMPANY_JOB_HEADERS = PRE_EMPLOYMENT_HEADERS + ['employment_type']
SCRAPER_EXTRA_HEADERS = EXTRA_HEADERS + ['employment_type']

def company_headers(headers):
    return headers in (PRE_EMPLOYMENT_HEADERS, COMPANY_JOB_HEADERS)

def append_report_headers(ws, old, new, current=None):
    # Only recognized prefix migrations; never move or overwrite existing cells.
    from gspread.utils import rowcol_to_a1
    if (ws.row_values(1) if current is None else current) == old:
        if ws.col_count < len(new):
            ws.resize(cols=len(new))
        ws.update([new[len(old):]], rowcol_to_a1(1,len(old)+1), value_input_option='RAW')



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


def company_tab(sh, name, known_tabs=None):
    import re
    import gspread
    if not name or len(name) > 100 or re.search(r"[:\\/?*\[\]]", name) or name.casefold() in {"jobs", "companies", "run log", "dashboard", "recent jobs", "company catalog", "recruiters", "today’s actions", "today's actions", "outreach", "sponsorship history", "recruiter log", "applied jobs", "follow ups"}:
        raise ValueError(f"Invalid or reserved company tab name: {name!r}")
    try:
        ws = known_tabs[name] if known_tabs is not None and name in known_tabs else sh.worksheet(name)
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
    header = ws.row_values(1)
    if header == OLD_COMPANY_HEADERS:
        ws.insert_cols([EXTRA_HEADERS], col=21, value_input_option="RAW")
        header = ws.row_values(1)
    if header == PRE_EMPLOYMENT_HEADERS:
        append_report_headers(ws, PRE_EMPLOYMENT_HEADERS, COMPANY_JOB_HEADERS, header)
        header = ws.row_values(1)
    if header != COMPANY_JOB_HEADERS:
        raise ValueError(f"Header mismatch in {name}; no rows overwritten")
    return ws


def update_company_tabs(sh, legacy, companies, current, now, complete=None, observed=None, rejected=None):
    from .eligibility import stored_reason
    from .source_migration import retired_prefixes
    sources = {c['company']: (c['ats_type'], c['board_token']) for c in companies}
    rejected = rejected or {}
    old_rows = read_jobs(legacy) if legacy is not None else []
    names = {}
    for name in [c["company"] for c in companies] + [row["company"] for _, row in old_rows if row.get("job_key")]:
        if name.casefold() in names and names[name.casefold()] != name:
            raise ValueError("Company names must have consistent capitalization")
        names[name.casefold()] = name
    stats = {"new": 0, "still_active": 0, "closed": 0}
    summary, recent, actions, applied = [], [], [], []
    # Reuse one worksheet directory and one formatting metadata read per run.
    known_tabs = {ws.title: ws for ws in sh.worksheets()}
    meta = sh.fetch_sheet_metadata(params={"fields": "sheets(properties(sheetId),conditionalFormats,basicFilter)"})
    by_id = {x["properties"]["sheetId"]: x for x in meta.get("sheets", [])}
    by_company = {}
    for key, row in current.items():
        by_company.setdefault(row["company"].casefold(), {})[key] = row
    changed_cells = 0
    for name in names.values():
        ws = company_tab(sh, name, known_tabs)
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
        matches = by_company.get(name.casefold(), {})
        safe = {name} if name in (complete or set()) else set()
        # A posting still on the board but no longer matching is not expired.
        candidates = [(n, row) for n, row in existing if row.get("job_key") in matches or row.get("job_key") not in (observed or set())]
        updates, appends, counts = plan_changes(candidates, matches, safe, now,
                                                retired_prefixes=retired_prefixes(name, *sources.get(name, ('', ''))))
        excluded = [(n, {**row, 'status': 'Excluded'}) for n, row in existing
                    if row.get('job_key') not in matches and (row.get('job_key') in rejected or stored_reason(row))
                    and row.get('status') != 'Excluded']
        excluded_keys = {row['job_key'] for _, row in excluded}
        updates = [(n,row) for n,row in updates if row.get('job_key') not in excluded_keys] + excluded
        changed_cells += apply_changes(ws, updates, appends, COMPANY_JOB_HEADERS, existing=existing)
        if (existing or appends) and needs_posting_sort(existing, updates, appends):
            ws.sort((1, "des"), range=f"A2:Z{max(2, len(existing) + len(appends) + 1)}")
        rows = {row["job_key"]: row for _, row in existing if row.get("job_key")}
        for _, row in updates:
            rows[row["job_key"]] = {**rows.get(row["job_key"], {}), **row}
        for row in appends:
            rows[row["job_key"]] = row
        active = [v for v in rows.values() if v.get("status") == "Active"]
        summary.append([name, len(rows), len(active), counts["new"], sum(v.get("tracking_status") == "Applied" for v in rows.values()), sum(v.get("status") == "Closed" for v in rows.values())])
        for row in rows.values():
            if is_applied(row):
                applied.append([row.get(k, "") for k in APPLIED_HEADERS])
        for row in active:
            if not needs_application(row):
                continue
            try:
                age = (datetime.strptime(now[:10], "%Y-%m-%d") - datetime.strptime(row.get("posted_date", "")[:10], "%Y-%m-%d")).days
            except ValueError:
                continue
            if 0 <= age <= 7:
                recent.append([row.get(k, "") for k in ("posted_date","company","title","location","tech_stack","sponsorship","job_url","tracking_status")])
        from .actions import rank_job
        for row in active:
            if needs_application(row):
                actions.append(rank_job(row, now))
        metadata = by_id.get(ws.id)
        filter_unapplied(sh, ws, metadata)
        format_company(sh, ws, metadata)
        for key in stats:
            stats[key] += counts[key]
    print(f"Incremental company publication: {changed_cells} scraper cells changed", flush=True)
    refresh_view(sh, "Dashboard", ["company","total","active","new_this_run","applied","closed"], summary)
    refresh_view(sh, "Recent jobs", ["posted_date","company","title","location","tech_stack","sponsorship","job_url","tracking_status"], sorted(recent, reverse=True))
    refresh_view(sh, "Applied jobs", APPLIED_HEADERS, sorted(applied, key=lambda r: r[0], reverse=True))
    refresh_recruiter_queue(sh, summary)
    from .actions import refresh_actions
    refresh_actions(sh, actions, now)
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


SOURCE_BATCH=6

def company_values(sh,tabs,names):
    """Use bounded batch reads; a missing response must not shift row identities."""
    names=list(dict.fromkeys(name for name in names if name in tabs))
    from gspread.utils import rowcol_to_a1
    for offset in range(0,len(names),SOURCE_BATCH):
        chunk=names[offset:offset+SOURCE_BATCH]
        ranges=["'"+name.replace("'","''")+"'!A:"+rowcol_to_a1(1,min(tabs[name].col_count,len(COMPANY_JOB_HEADERS)))[:-1] for name in chunk]
        payload=sh.values_batch_get(ranges,params={"valueRenderOption":"FORMATTED_VALUE","majorDimension":"ROWS"})
        entries=payload.get("valueRanges",[])
        if len(entries)!=len(chunk):
            raise ValueError("Incomplete company source batch")
        for name,entry in zip(chunk,entries):
            returned=entry.get("range","").rsplit("!",1)[0]
            if returned.startswith("'") and returned.endswith("'"):
                returned=returned[1:-1].replace("''","'")
            if returned!=name:
                raise ValueError("Unexpected company source range")
            values=entry.get("values",[])
            if not values or not company_headers(values[0]):
                raise ValueError("Company header mismatch")
            yield name, values


def read_jobs(ws):
    vals = ws.get_all_values()[1:]
    return [(i, row_to_dict(v)) for i, v in enumerate(vals, start=2)]


def _cell_text(value):
    # Sheets get_all_values returns formatted strings, including booleans.
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    return str(value)


def plan_cell_updates(updates, existing, headers):
    """Return contiguous changed scraper ranges; never touch manual columns."""
    from gspread.utils import rowcol_to_a1
    previous = dict(existing)
    data = []
    # Merge consecutive columns of each changed row, then adjacent rows with
    # the same column span. The source value, including explicit blanks, wins.
    blocks = {}
    for n, row in updates:
        old = previous.get(n)
        if old is None:
            raise ValueError("Missing original row for incremental update")
        runs = []
        for i, field in enumerate(headers, 1):
            if field not in SCRAPER_COLS and field not in SCRAPER_EXTRA_HEADERS:
                continue
            value = row.get(field, "")
            if _cell_text(value) == _cell_text(old.get(field, "")):
                continue
            if runs and runs[-1][1] == i - 1:
                start, _, values = runs[-1]
                runs[-1] = (start, i, values + [value if value is not None else ""])
            else:
                runs.append((i, i, [value if value is not None else ""]))
        for first, last, values in runs:
            blocks.setdefault((first, last), []).append((n, values))
    for (first, last), entries in blocks.items():
        first_row = last_row = None
        values = []
        for n, cells in sorted(entries):
            if last_row is not None and n != last_row + 1:
                data.append({"range": f"{rowcol_to_a1(first_row, first)}:{rowcol_to_a1(last_row, last)}", "values": values})
                values = []
            if not values:
                first_row = n
            last_row = n
            values.append(cells)
        if values:
            data.append({"range": f"{rowcol_to_a1(first_row, first)}:{rowcol_to_a1(last_row, last)}", "values": values})
    return data


def needs_posting_sort(existing, updates, appends):
    if appends:
        return True
    previous = dict(existing)
    if any(_cell_text(row.get("posted_date", "")) != _cell_text(previous[n].get("posted_date", "")) for n, row in updates):
        return True
    # Only skip sorting when the existing order is visibly correct for ISO dates.
    dates = [_cell_text(row.get("posted_date", "")) for _, row in existing]
    for value in dates:
        if value:
            try:
                if datetime.strptime(value, "%Y-%m-%d").strftime("%Y-%m-%d") != value:
                    return True
            except ValueError:
                return True
    return dates != sorted(dates, reverse=True)


def apply_changes(ws, updates, appends, headers=HEADERS, *, existing=None):
    if existing is None:
        from gspread.utils import rowcol_to_a1
        # Scraper-owned columns can be separated by manual columns. Write only
        # actual contiguous ranges; never overwrite manual status or notes.
        spans = []
        for i, h in enumerate(headers, 1):
            if h in SCRAPER_COLS or h in SCRAPER_EXTRA_HEADERS:
                if spans and spans[-1][-1] == i-1:
                    spans[-1].append(i)
                else:
                    spans.append([i])
        data = [{"range": f"{rowcol_to_a1(n, span[0])}:{rowcol_to_a1(n, span[-1])}",
                 "values": [dict_to_list(row, [headers[i-1] for i in span])]}
                for n, row in updates for span in spans]
    else:
        data = plan_cell_updates(updates, existing, headers)
    for i in range(0, len(data), 500):
        ws.batch_update(data[i:i + 500], value_input_option="RAW")
    if appends:
        ws.append_rows([dict_to_list(r, headers) for r in appends], value_input_option="RAW")
    return sum(len(row) for entry in data for row in entry["values"])

def refresh_view(sh, name, headers, rows):
    ws = _get_or_create(sh, name, headers)
    if ws.row_values(1) != headers:
        raise ValueError(f"Unexpected header in {name}")
    # Replace derived report values in one atomic Sheets batch, not clear then write.
    # updateCells clears uncovered userEnteredValue fields inside the specified range.
    values = [headers] + list(rows)
    end_row = max(ws.row_count, len(values))
    requests = []
    if end_row > ws.row_count:
        requests.append({"updateSheetProperties":{"properties":{"sheetId":ws.id,"gridProperties":{"rowCount":end_row}},"fields":"gridProperties.rowCount"}})
    requests.append({"updateCells":{"range":{"sheetId":ws.id,"startRowIndex":0,"endRowIndex":end_row,
        "startColumnIndex":0,"endColumnIndex":ws.col_count},
        "rows":[{"values":[{"userEnteredValue":({"boolValue":v} if isinstance(v,bool) else {"numberValue":v} if isinstance(v,(int,float)) else {"stringValue":str(v)})} if v is not None else {} for v in row]} for row in values],
        "fields":"userEnteredValue"}})
    sh.batch_update({"requests":requests})


def format_company(sh, ws, metadata=None):
    # Install rules once; ISO source dates are stored as text.
    if getattr(ws, "_properties", {}).get("gridProperties", {}).get("frozenRowCount", 0) != 1:
        ws.freeze(rows=1)
    # Conditional formatting is installed only when absent.
    if metadata is None:
        meta = sh.fetch_sheet_metadata(params={"fields": "sheets(properties(sheetId),conditionalFormats)"})
        metadata = next((x for x in meta.get("sheets", []) if x["properties"]["sheetId"] == ws.id), {})
    existing = metadata.get("conditionalFormats", [])
    if existing:
        return
    requests = []
    for formula, color in [
        ('=IFERROR(AND($A2<>"",DATEVALUE($A2)=TODAY()),FALSE)', {"red": .80,"green": .95,"blue": .83}),
        ('=IFERROR(AND($A2<>"",DATEVALUE($A2)<TODAY(),DATEVALUE($A2)>=TODAY()-7),FALSE)', {"red": 1,"green": .95,"blue": .75}),
    ]:
        requests.append({"addConditionalFormatRule": {"index": 0, "rule": {"ranges": [{"sheetId": ws.id,"startRowIndex": 1,"startColumnIndex": 0,"endColumnIndex": len(COMPANY_JOB_HEADERS)}], "booleanRule": {"condition": {"type": "CUSTOM_FORMULA","values": [{"userEnteredValue": formula}]}, "format": {"backgroundColor": color}}}}})
    sh.batch_update({"requests": requests})

def refresh_recruiter_queue(sh, summary):
    from urllib.parse import urlencode
    headers = ["company", "linkedin_people_search", "public_web_search", "recruiter_name",
               "recruiter_title", "linkedin_profile", "job_url", "association_evidence",
               "outreach_status", "date_contacted", "follow_up_date", "notes"]
    ws = _get_or_create(sh, "Recruiters", headers)
    if ws.row_values(1) != headers:
        raise ValueError("Recruiters header mismatch; no outreach data overwritten")
    existing = {r[0].strip().casefold() for r in ws.get_all_values()[1:] if r and r[0].strip()}
    rows = []
    for name, *_ in summary:
        if name.casefold() in existing:
            continue
        people = "https://www.linkedin.com/search/results/people/?" + urlencode(
            {"keywords": name + " technical recruiter engineering"})
        web = "https://www.google.com/search?" + urlencode(
            {"q": 'site:linkedin.com/in/ "' + name + '" ("technical recruiter" OR "engineering recruiter" OR "talent acquisition")'})
        rows.append([name, people, web, "", "", "", "", "", "Not contacted", "", "", ""])
        existing.add(name.casefold())
    if rows:
        ws.append_rows(rows, value_input_option="RAW")

APPLIED_HEADERS = ["posted_date", "company", "title", "tracking_status", "job_url", "status", "notes", "job_key"]

def is_applied(row):
    return str(row.get("tracking_status", "")).strip().casefold() in {"applied", "interview", "offer", "rejected", "accepted", "withdrawn"}

def needs_application(row):
    return str(row.get("tracking_status", "")).strip().casefold() in {"", "new", "interested"}

def filter_unapplied(sh, ws, metadata=None):
    # A filter hides completed applications without deleting any data or notes.
    index = COMPANY_JOB_HEADERS.index("tracking_status")
    target = {
        "range": {"sheetId": ws.id, "startRowIndex": 0, "startColumnIndex": 0,
                  "endColumnIndex": len(COMPANY_JOB_HEADERS)},
        "filterSpecs": [{"columnIndex": index, "filterCriteria": {"hiddenValues": [
            "Applied", "Interview", "Offer", "Rejected", "Accepted", "Withdrawn", "Ignore"
        ]}}, {"columnIndex": COMPANY_JOB_HEADERS.index("status"), "filterCriteria": {"hiddenValues": ["Excluded"]}}]
    }
    existing = (metadata or {}).get("basicFilter", {})
    # The API may return legacy criteria alongside filterSpecs. Only skip when
    # the exact desired range and criteria are present and no sort is configured.
    current_range=dict(existing.get("range", {}))
    current_range.setdefault("startRowIndex", 0)
    current_range.setdefault("startColumnIndex", 0)
    if (current_range == target["range"] and not existing.get("sortSpecs")
            and existing.get("filterSpecs") == target["filterSpecs"]):
        return
    sh.batch_update({"requests": [{"setBasicFilter": {"filter": target}}]})

