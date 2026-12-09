"""Passive, bounded operational diagnostics; never store request or row data."""
from collections import deque
from datetime import datetime, timezone
from threading import Lock
import time

WARNING_SECONDS = 4 * 3600
EXPIRY_SECONDS = 8 * 3600
WINDOW_MINUTES = 15


def mirror_status(row, *, configured, paused=False, now=None):
    """Describe the latest complete import, not employer posting freshness."""
    result = {"last_snapshot_at": None, "mirror_status": "not_configured",
              "snapshot_age_seconds": None, "generation_complete": None}
    if not configured:
        return result
    if row is None:
        result["mirror_status"] = "no_snapshot"
        return result
    completed, sheets, jobs, applications, generation_count = row
    now = now or datetime.now(timezone.utc)
    age = max(0, int((now - completed).total_seconds()))
    complete = sheets > 0 and generation_count == sheets
    result.update(last_snapshot_at=completed.isoformat(), sheet_count=sheets,
                  job_count=jobs, application_count=applications,
                  snapshot_age_seconds=age, generation_complete=complete)
    if paused or not complete:
        status = "invalidated"
    elif age >= EXPIRY_SECONDS:
        status = "stale"
    elif age >= WARNING_SECONDS:
        status = "aging"
    else:
        status = "current"
    result["mirror_status"] = status
    return result


# Aggregate only existing data operations. Never retain URL parameters, account
# identities, credentials, exception messages or payloads. No probes or timers.
DATA_ROUTES = frozenset(("/api/views/{view}", "/api/jobs", "/api/jobs/status",
                         "/api/applications"))


class RecentTraffic:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = Lock()
        self.buckets = deque(maxlen=WINDOW_MINUTES)

    def _prune(self, minute):
        while self.buckets and self.buckets[0][0] <= minute - WINDOW_MINUTES:
            self.buckets.popleft()

    def record(self, route, status, elapsed_ms):
        if route not in DATA_ROUTES or not (200 <= status < 300 or 500 <= status < 600):
            return
        with self.lock:
            minute = int(self.clock() // 60)
            self._prune(minute)
            if not self.buckets or self.buckets[-1][0] != minute:
                self.buckets.append([minute, 0, 0, 0])
            bucket = self.buckets[-1]
            bucket[1] += 1
            bucket[2] += int(status >= 500)
            bucket[3] += int(elapsed_ms >= 1000)

    def snapshot(self):
        with self.lock:
            self._prune(int(self.clock() // 60))
            return {"window_minutes": WINDOW_MINUTES,
                    "requests": sum(b[1] for b in self.buckets),
                    "server_errors": sum(b[2] for b in self.buckets),
                    "slow_requests": sum(b[3] for b in self.buckets),
                    "scope": "current_process_data_requests"}
