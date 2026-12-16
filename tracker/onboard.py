"""Explicit, one-time batch 1 onboarding. Never overwrite existing company rows."""
from .board_integrity import complete_board
from .collection_outcome import source_hold

BATCH = [
    ("DoorDash", "doordashusa"), ("StockX", "stockx"), ("Faire", "faire"),
    ("Flexport", "flexport"), ("Klaviyo", "klaviyo"), ("Attentive", "attentive"),
    ("Affirm", "affirm"), ("Chime", "chime"), ("Upgrade", "upgrade"), ("Oura", "oura"),
]

def pending_rows(existing):
    names = {c["company"].strip().casefold() for c in existing}
    tokens = {c["board_token"].strip().casefold() for c in existing if c["ats_type"] == "greenhouse"}
    return [(n,t) for n,t in BATCH if n.casefold() not in names and t.casefold() not in tokens]

def onboard(ws, fetch, existing):
    """Only append boards that pass the actual production adapter smoke check.
    Return fetched jobs for reuse in the same run to avoid redundant requests.
    """
    ready, jobs = [], {}
    for name, token in pending_rows(existing):
        if hold := source_hold(name, "greenhouse", token):
            print(f"Batch 1: {name} not enabled ({hold})")
            continue
        try:
            found = fetch("greenhouse", token, name)
            if not complete_board(found) or not all(j.id and j.title and j.url for j in found):
                raise ValueError("Empty or incomplete board")
        except Exception as exc:
            print(f"Batch 1: {name} not enabled ({type(exc).__name__}); retry next run")
            continue
        ready.append([name, f"https://job-boards.greenhouse.io/{token}", "greenhouse", token, "TRUE"])
        jobs[name] = found
        print(f"Batch 1: {name} validated: {len(found)} postings")
    if ready:
        ws.append_rows(ready, value_input_option="RAW")
    return jobs

