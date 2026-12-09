"""Conservative absolute listing URL validation shared by generated reports."""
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
