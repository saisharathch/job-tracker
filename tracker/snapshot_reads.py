"""Shared canonical job eligibility for the API and edge snapshot publisher."""
from tracker import sheet, eligibility, posting_freshness

def canonical_rows(tabs):
    if "Companies" not in tabs:return None
    _,companies=tabs["Companies"]
    names=list(dict.fromkeys(r[0].strip() for r in companies if r and r[0].strip() and (len(r)<5 or r[4].strip().upper()!="FALSE")))
    if not names:return None
    # The full generation count is validated above; companies without worksheets are skipped as in Sheets.
    names=[n for n in names if n in tabs and tabs[n][0]==sheet.COMPANY_JOB_HEADERS]
    return [(n,i,dict(zip(tabs[n][0],row))) for n in names for i,row in enumerate(tabs[n][1],2) if any(row)]

def browse_rows(rows,today,saved=False):
    output=[]; seen=set()
    for _,_,row in rows:
        key=row.get("job_key")
        if not key or key in seen:continue
        if saved:
            if row.get("tracking_status","").strip().casefold()!="interested":continue
        elif eligibility.stored_reason(row) or row.get("sponsorship")=="Not available" or not posting_freshness.available(row,today):continue
        seen.add(key);output.append(row)
    return output

def match_values(values, canonical, today):
    if canonical is None or not values:
        return None
    headers=values[0]
    if "company" not in headers or "job_key" not in headers:
        return None
    eligible={(r.get("company"),r.get("job_key")) for r in browse_rows(canonical,today)}
    return [headers]+[row for row in values[1:] if (dict(zip(headers,row)).get("company"),dict(zip(headers,row)).get("job_key")) in eligible]

def edge_matches(snapshots, today):
    """Same selection as Render's mirror-backed Top Matches, at a given UTC day."""
    if "Top Matches" not in snapshots:
        return None
    headers, rows=snapshots["Top Matches"]
    values=match_values([headers,*rows],canonical_rows(snapshots),today)
    if values is None:
        return None
    records=[dict(zip(headers,r)) for r in values[1:] if any(r)]
    if "posted_date" in headers:
        records=[r for r in records if posting_freshness.recent(r.get("posted_date"),today)]
    return {"columns":headers,"rows":records,"source":"postgresql"}
