"""Cross-source duplicate handling: prefer the company's own ATS over aggregators."""
import re

RANK = {"hiringcafe": 1, "indeed": 2}      # anything else (greenhouse/ashby/lever/custom) = 0
_SUFFIX = re.compile(r"\b(?:inc|llc|ltd|corp|corporation|co|company|technologies|technology|labs)\b\.?", re.I)


def norm(company, title, location):
    c = re.sub(r"[^a-z0-9]", "", _SUFFIX.sub("", (company or "").lower()))
    t = re.sub(r"[^a-z0-9]", "", (title or "").lower())
    city = re.split(r"[,;(/-]", (location or "").strip().lower())[0].strip()
    city = re.sub(r"[^a-z]", "", city) or "remote"
    return f"{c}|{t}|{city}"


def rank(source):
    return RANK.get(source, 0)


def dedupe(current: dict, existing_rows):
    """Drop lower-priority duplicates of jobs already known (this run or in the sheet).
    Returns (kept_dict, skipped_count)."""
    seen = {}
    for _, r in existing_rows:
        if r.get("job_key") and r.get("status") != "Closed":
            seen.setdefault(norm(r["company"], r["title"], r["location"]), (r["job_key"], rank(r["source"])))
    kept, skipped = {}, 0
    for key, row in sorted(current.items(), key=lambda kv: rank(kv[1]["source"])):
        nk = norm(row["company"], row["title"], row["location"])
        prev = seen.get(nk)
        if prev and prev[0] != key and prev[1] <= rank(row["source"]):
            skipped += 1
            continue
        seen[nk] = (key, rank(row["source"]))
        kept[key] = row
    return kept, skipped
