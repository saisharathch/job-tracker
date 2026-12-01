"""Conservative posting date extraction: never use discovery or update timestamps."""
import re
from datetime import date,datetime,timezone
MONTH=r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
DATE=r"(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4}|"+MONTH+r"\.?\s+\d{1,2},?\s+\d{4}|\d{1,2}\s+"+MONTH+r"\.?\s+\d{4})"
LABEL=re.compile(r"\b(?:date\s+posted|posting\s+date|posted\s+date|originally\s+posted|job\s+posted|posted\s+on|posted|datePosted)\s*[:=]?\s*[\"']?("+DATE+r")(?!\d)",re.I)
def exact(value,today=None):
    today=today or datetime.now(timezone.utc).date()
    text=str(value or "").strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}(?:T\d{2}:\d{2}:\d{2}.*)?",text):
        text=text[:10]
    text=re.sub(r"\bSept\b","Sep",text,flags=re.I).replace(".","").replace(",","")
    text=" ".join(text.split())
    for fmt in ("%Y-%m-%d","%m/%d/%Y","%B %d %Y","%b %d %Y","%d %B %Y","%d %b %Y"):
        try:
            d=datetime.strptime(text,fmt).date()
            return d.isoformat() if date(2000,1,1)<=d<=today else ""
        except ValueError: pass
    return ""
def indexed(entries,today=None):
    """Only explicitly labelled absolute dates in the listing excerpt.
    Search result timestamps and relative labels may be stale; ignore both.
    Multiple conflicting dates are resolved conservatively to the oldest.
    """
    dates=[]
    for e in entries:
        for m in LABEL.finditer(str(e.get("content",""))[:700]):
            d=exact(m[1],today)
            if d: dates.append(d)
    return min(dates,default="")
def preserve(prior,candidate,today=None):
    """Never erase a known date or make a requisition newer on weak evidence."""
    return min((d for d in (exact(prior,today),exact(candidate,today)) if d),default="")
def workday_date(info,entry=None,today=None):
    """Prefer explicit posting fields; startDate is the existing Workday fallback.
    Relative listing labels are not exact dates, especially in cached queues.
    """
    entry=entry or {}
    for field in ("datePosted","postedDate","postingDate","startDate"):
        d=exact(info.get(field),today)
        if d:return d
    for obj in (info,entry):
        d=exact(obj.get("postedOn"),today)
        if d:return d
    return ""
