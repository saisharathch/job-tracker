"""Generate the Home directory without deleting or moving original data."""
from . import sheet

HEADERS = ["Company", "ATS", "Open jobs", "New this run", "Applied", "Recruiters", "Open jobs tab", "Open recruiters tab"]
DISPLAY_HEADERS = HEADERS[:3]+["New this run / indexed today"]+HEADERS[4:]+["Pending verification"]
STATUS_HEADERS = DISPLAY_HEADERS+["Discovery status"]
SUPPORT = {"Jobs", "Companies", "Company catalog", "Dashboard", "Recent jobs", "Recruiters", "Outreach", "Follow ups", "Run log", "Recruiter log", "Sponsorship history"}

def walmart_counts(values, fallback_new=0, now=None):
    """Read the actual company tab after publication, not the earlier dashboard snapshot."""
    from datetime import datetime, timezone
    today=(now or datetime.now(timezone.utc)).date().isoformat()
    rows=[dict(zip(values[0],r)) for r in values[1:]] if values else []
    available=[r for r in rows if r.get("status") in ("Active","Pending verification") and sheet.needs_application(r)]
    pending=sum(r.get("status")=="Pending verification" for r in available)
    new_pending=sum(r.get("status")=="Pending verification" and r.get("first_seen","")[:10]==today for r in available)
    return len(available), int(fallback_new or 0)+new_pending, pending

def run():
    sh = sheet.connect()
    tabs = {w.title: w for w in sh.worksheets()}
    companies = sheet.read_companies(tabs["Companies"])
    metrics = {r[0]: r for r in tabs["Dashboard"].get_all_values()[1:] if len(r) >= 6} if "Dashboard" in tabs else {}
    home = sheet._get_or_create(sh, "Home", HEADERS)
    actual_headers = home.row_values(1)
    # Top Matches owns K1; Home owns only A:J. Preserve the link.
    if actual_headers not in (HEADERS, HEADERS+["Pending verification"], DISPLAY_HEADERS, STATUS_HEADERS, STATUS_HEADERS+["Top Matches"]):
        raise ValueError("Home header mismatch; no data overwritten")
    discovery={}
    if "Bulk discovery log" in tabs:
        for raw in tabs["Bulk discovery log"].get_all_values()[1:]:
            if len(raw)>=6: discovery[raw[0]]=raw[5]
    rows, links = [], []
    seen = set()
    for c in companies:
        name = c["company"]
        if not name or name in seen or not c["enabled"]:
            continue
        seen.add(name)
        jobs = tabs.get(name)
        recruiters = tabs.get(name + " - Recruiters")
        m = metrics.get(name, [])
        count = len([r for r in recruiters.get_all_values()[1:] if len(r)>1 and r[1]]) if recruiters else 0
        pending=0
        open_count=m[2] if m else ""
        new_count=m[3] if m else ""
        ats=c["ats_type"]
        if (name.casefold()=="walmart" or c["ats_type"]=="indexed") and jobs is not None:
            open_count,new_count,pending=walmart_counts(jobs.get_all_values(),new_count)
            ats="Workday + Tavily" if name.casefold()=="walmart" else "Official index + Tavily"
            print(f"Home {name}: available={open_count}, pending={pending}, new including today's indexed={new_count}",flush=True)
        status="Jobs available" if int(open_count or 0)>0 else "No matching jobs yet"
        if name in discovery and not discovery[name].endswith("Search OK"):
            status="Discovery issue: "+discovery[name]
        elif c["ats_type"]=="indexed" and name not in discovery and name.casefold()!="target":
            status="Awaiting discovery" if not int(open_count or 0) else status
        rows.append([name, ats, open_count, new_count, m[4] if m else "", count, False, False,pending,status])
    if len(rows)+1 > home.row_count:
        home.resize(rows=len(rows)+100)
    old_count = len(home.get_all_values())
    if home.col_count<10: home.resize(cols=10)
    home.update([STATUS_HEADERS]+rows, "A1", value_input_option="RAW")
    if old_count > len(rows)+1:
        home.batch_clear([f"A{len(rows)+2}:J{old_count}"])
    requests = [
        {"updateSheetProperties":{"properties":{"sheetId":home.id,"hidden":False,"index":0},"fields":"hidden,index"}},
        {"setDataValidation":{"range":{"sheetId":home.id,"startRowIndex":1,"endRowIndex":max(2,len(rows)+1),"startColumnIndex":6,"endColumnIndex":8},"rule":{"condition":{"type":"BOOLEAN"},"strict":True,"showCustomUi":True}}},
    ]
    for start,end,width in [(0,1,180),(1,2,120),(2,6,110),(6,9,155),(9,10,210)]:
        requests.append({"updateDimensionProperties":{"range":{"sheetId":home.id,"dimension":"COLUMNS","startIndex":start,"endIndex":end},"properties":{"pixelSize":width},"fields":"pixelSize"}})
    sh.batch_update({"requests":requests})
    home.format("A1:J1", {"backgroundColor":{"red":.10,"green":.26,"blue":.23},"textFormat":{"bold":True,"foregroundColor":{"red":1,"green":1,"blue":1}},"wrapStrategy":"WRAP"})
    home.freeze(rows=1)
    print(f"Home directory refreshed: {len(rows)} companies. Install the bound navigation script once to enable checkboxes and compact mode.")

if __name__ == "__main__":
    run()
