"""Fail-safe integrity checks for single-response ATS career boards.

A usable partial response may refresh confirmed records, but it is never
evidence that other requisitions disappeared. Keep the list interface used by
existing adapters and carry a small, non-sensitive integrity summary.
"""
from collections import Counter
from urllib.parse import urlsplit


class BoardBatch(list):
    def __init__(self, jobs=(), issues=None):
        super().__init__(jobs)
        self.issues = dict(issues or {})

    @property
    def complete(self):
        return not self.issues


def complete_board(jobs):
    """Legacy adapter/test lists still need full descriptions; partial batches never qualify."""
    return bool(jobs) and getattr(jobs, "complete", True) and all(
        isinstance(j.description, str) and j.description.strip() for j in jobs
    )


def _identity(value):
    return isinstance(value, (str, int)) and not isinstance(value, bool) and bool(str(value).strip())


def _required_text(value):
    return isinstance(value, str) and bool(value.strip())


def _safe_listing_url(value):
    if not _required_text(value):
        return False
    try:
        url = urlsplit(value)
        return url.scheme == "https" and bool(url.hostname) and not url.username and not url.password
    except ValueError:
        return False


def _valid_job(job):
    return (_identity(job.id) and _required_text(job.title) and _safe_listing_url(job.url)
            and _required_text(job.description) and isinstance(job.location, str)
            and isinstance(job.department, str) and isinstance(job.salary, str)
            and isinstance(job.posted, str))


def parse_board(entries, parse, *, reported_total=None, hidden=None, issues=None):
    """Validate the envelope and isolate malformed rows without erasing usable peers.

    Keep duplicate valid observations for the existing matcher's conservative
    duplicate/exclusion resolution, but flag the batch as incomplete.
    """
    if not isinstance(entries, list):
        raise ValueError("Unexpected ATS board listings envelope")
    counts = Counter(issues or {})
    if reported_total is not None:
        # Reject fractional, boolean, negative, or non-numeric reported totals.
        if (isinstance(reported_total, bool) or
                not str(reported_total).isdigit() or int(reported_total) != len(entries)):
            counts["reported_total_mismatch"] += 1
    jobs, seen = [], set()
    for entry in entries:
        if not isinstance(entry, dict):
            counts["malformed_record"] += 1
            continue
        if hidden and hidden(entry):
            continue
        if not _identity(entry.get("id")):
            counts["missing_identity"] += 1
            continue
        identity = str(entry["id"])
        if identity in seen:
            counts["duplicate_identity"] += 1
        seen.add(identity)
        try:
            job = parse(entry)
            if not _valid_job(job):
                counts["incomplete_record"] += 1
                continue
        except (AttributeError, KeyError, TypeError, ValueError, OverflowError, OSError):
            counts["malformed_record"] += 1
            continue
        jobs.append(job)
    if counts and not jobs:
        raise ValueError("ATS board contains no usable records; completeness unconfirmed")
    return BoardBatch(jobs, counts)
