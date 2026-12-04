"""Throttle Sheets requests and retry quota rejections and safe transient failures."""
import random
import time
from gspread.http_client import HTTPClient
from gspread.exceptions import APIError

class QuotaHTTPClient(HTTPClient):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._last_request = None

    def request(self, *args, **kwargs):
        for attempt in range(6):
            if self._last_request is not None:
                time.sleep(max(0, 1.1 - (time.monotonic() - self._last_request)))
            self._last_request = time.monotonic()
            try:
                return super().request(*args, **kwargs)
            except APIError as exc:
                status = exc.response.status_code
                method = str(args[0] if args else kwargs.get("method", "")).lower()
                url = str(args[1] if len(args)>1 else kwargs.get("endpoint", ""))
                # Reads, exact range overwrites and clears are repeatable.
                # Never blindly replay append/create or arbitrary batch writes.
                safe = method in ("get", "put") or (method == "post" and url.endswith(":clear"))
                # Only replay batch operations that set explicit formatting or validation.
                body = kwargs.get("json")
                requests = body.get("requests") if isinstance(body, dict) else None
                if method == "post" and url.endswith(":batchUpdate") and isinstance(requests,list) and requests:
                    safe = all(isinstance(r,dict) and len(r)==1 and next(iter(r)) in
                               ("repeatCell","setDataValidation") for r in requests)
                if attempt == 5 or (status != 429 and not (safe and status in (500,502,503,504))):
                    raise
                delay = (min(120, 60 * 2**attempt) if status == 429 else min(30, 2**attempt)) + random.uniform(0, 2)
                print(f"Sheets HTTP {status}; retrying in {delay:.0f}s", flush=True)
                time.sleep(delay)
