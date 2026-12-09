"""Throttle Sheets requests and retry quota rejections and safe transient failures."""
import random
import time
from gspread.http_client import HTTPClient
from gspread.exceptions import APIError
from requests.exceptions import ConnectionError, Timeout

def repeatable(method,url,body=None):
    method=method.lower()
    if method in ("get","head","put") or (method=="post" and url.endswith(":clear")):
        return True
    requests=body.get("requests") if isinstance(body,dict) else None
    return bool(method=="post" and url.endswith(":batchUpdate") and isinstance(requests,list) and requests
                and all(isinstance(r,dict) and len(r)==1 and next(iter(r)) in
                        ("repeatCell","setDataValidation") for r in requests))

class QuotaHTTPClient(HTTPClient):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._last_request = None

    def request(self, *args, **kwargs):
        method=str(args[0] if args else kwargs.get("method","")).lower()
        url=str(args[1] if len(args)>1 else kwargs.get("endpoint",""))
        safe=repeatable(method,url,kwargs.get("json"))
        for attempt in range(6):
            if self._last_request is not None:
                time.sleep(max(0,1.1-(time.monotonic()-self._last_request)))
            self._last_request=time.monotonic()
            try:
                return super().request(*args,**kwargs)
            except (ConnectionError,Timeout):
                # The server may have received a write before transport failed.
                # Never retry append/create/arbitrary batches on ambiguous failure.
                if not safe or attempt==5:
                    raise
                delay=min(30,2**attempt)+random.uniform(0,2)
                print(f"Sheets transport interruption; retrying in {delay:.0f}s",flush=True)
                time.sleep(delay)
            except APIError as exc:
                status=exc.response.status_code
                if attempt==5 or (status!=429 and not (safe and status in (500,502,503,504))):
                    raise
                delay=min(120,60*2**attempt) if status==429 else min(30,2**attempt)
                try:
                    requested=float(exc.response.headers.get("Retry-After","0"))
                except (TypeError,ValueError):
                    requested=0
                if requested>120:
                    raise
                delay=max(delay,requested)+random.uniform(0,2)
                print(f"Sheets HTTP {status}; retrying in {delay:.0f}s",flush=True)
                time.sleep(delay)
