"""Generate the Home directory without deleting or moving original data."""
from . import sheet

HEADERS = ["Company", "ATS", "Open jobs", "New this run", "Applied", "Recruiters", "Open jobs tab", "Open recruiters tab"]
SUPPORT = {"Jobs", "Companies", "Company catalog", "Dashboard", "Recent jobs", "Recruiters", "Outreach", "Follow ups", "Run log", "Recruiter log", "Sponsorship history"}

def run():
    sh = sheet.connect()
    tabs = {w.title: w for w in sh.worksheets()}
    companies = sheet.read_companies(tabs["Companies"])
    metrics = {r[0]: r for r in tabs["Dashboard"].get_all_values()[1:] if len(r) >= 6} if "Dashboard" in tabs else {}
    home = sheet._get_or_create(sh, "Home", HEADERS)
    if home.row_values(1) != HEADERS:
        raise ValueError("Home header mismatch; no data overwritten")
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
        rows.append([name, c["ats_type"], m[2] if m else "", m[3] if m else "", m[4] if m else "", count, False, False])
    if len(rows)+1 > home.row_count:
        home.resize(rows=len(rows)+100)
    old_count = len(home.get_all_values())
    home.update([HEADERS]+rows, "A1", value_input_option="RAW")
    if old_count > len(rows)+1:
        home.batch_clear([f"A{len(rows)+2}:H{old_count}"])
    requests = [
        {"updateSheetProperties":{"properties":{"sheetId":home.id,"hidden":False,"index":0},"fields":"hidden,index"}},
        {"setDataValidation":{"range":{"sheetId":home.id,"startRowIndex":1,"endRowIndex":max(2,len(rows)+1),"startColumnIndex":6,"endColumnIndex":8},"rule":{"condition":{"type":"BOOLEAN"},"strict":True,"showCustomUi":True}}},
    ]
    for start,end,width in [(0,1,180),(1,2,120),(2,6,110),(6,8,155)]:
        requests.append({"updateDimensionProperties":{"range":{"sheetId":home.id,"dimension":"COLUMNS","startIndex":start,"endIndex":end},"properties":{"pixelSize":width},"fields":"pixelSize"}})
    sh.batch_update({"requests":requests})
    home.format("A1:H1", {"backgroundColor":{"red":.10,"green":.26,"blue":.23},"textFormat":{"bold":True,"foregroundColor":{"red":1,"green":1,"blue":1}},"wrapStrategy":"WRAP"})
    home.freeze(rows=1)
    print(f"Home directory refreshed: {len(rows)} companies. Install the bound navigation script once to enable checkboxes and compact mode.")

if __name__ == "__main__":
    run()
