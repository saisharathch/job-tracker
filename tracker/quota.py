"""Throttle Sheets requests and retry explicit quota rejections only."""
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
                if exc.response.status_code != 429 or attempt == 5:
                    raise
                delay = min(120, 60 * 2**attempt) + random.uniform(0, 2)
                print(f"Sheets quota reached; retrying in {delay:.0f}s", flush=True)
                time.sleep(delay)
