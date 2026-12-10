"""Conservative absolute listing URL validation shared by generated reports."""
import re
from urllib.parse import urlsplit

def safe_listing(value):
    if not isinstance(value,str) or not value or any(c.isspace() or ord(c)<32 for c in value):
        return False
    if "\\" in value:
        return False
    try:
        url=urlsplit(value)
        # Access port to reject malformed numeric ports, without network I/O.
        port=url.port
        return (url.scheme in ("http","https") and bool(url.hostname)
                and not url.username and not url.password and port in (None,80,443))
    except ValueError:
        return False


def walmart_official_url(row):
    """Resolve an exact stored requisition, not a title match or homepage."""
    raw = row.get("job_url", "")
    if row.get("company") != "Walmart" or not safe_listing(raw):
        return ""
    try:
        u = urlsplit(raw)
        if u.scheme != "https" or u.port is not None:
            return ""
        if u.netloc == "careers.walmart.com":
            match = re.fullmatch(r"/us/en/jobs/(R-\d+)/?", u.path, re.I)
        elif u.netloc == "walmart.wd504.myworkdayjobs.com":
            match = re.fullmatch(r"/(?:[a-z]{2}-[a-z]{2}/)?WalmartExternal/job/(?:[^/]+/)+[^/]+_(R-\d+)/?", u.path, re.I)
        else:
            return ""
        jid = row.get("job_key", "").rsplit(":", 1)[-1].upper()
        return "https://careers.walmart.com/us/en/jobs/" + jid if match and match[1].upper() == jid else ""
    except (TypeError, ValueError):
        return ""


def walmart_verified(row):
    if row.get("company") != "Walmart":
        return True
    return (row.get("status") == "Active" and bool(walmart_official_url(row))
            and row.get("job_url") == walmart_official_url(row))
