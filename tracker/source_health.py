"""Private native ATS drift signals; never follow a replacement automatically."""
from collections import Counter
from urllib.parse import parse_qs, unquote, urlsplit

from .board_integrity import BoardBatch

API_HOSTS = {
    "boards-api.greenhouse.io": "greenhouse",
    "api.ashbyhq.com": "ashby",
    "api.lever.co": "lever",
}
LISTING_HOSTS = {
    "boards.greenhouse.io": "greenhouse",
    "job-boards.greenhouse.io": "greenhouse",
    "boards.eu.greenhouse.io": "greenhouse",
    "job-boards.eu.greenhouse.io": "greenhouse",
    "jobs.ashbyhq.com": "ashby",
    "jobs.lever.co": "lever",
    "jobs.eu.lever.co": "lever",
}
NATIVE = frozenset(API_HOSTS.values())


class SourceDrift(ValueError):
    """An observed identity conflict, not confirmed permission or migration."""


def native_api(url):
    parsed = urlsplit(url)
    return API_HOSTS.get(parsed.hostname) if parsed.scheme == "https" else None


def reject_redirect(response):
    if 300 <= response.status_code < 400:
        # Never emit Location: arbitrary redirect URLs may carry private data.
        raise SourceDrift(f"Native board HTTP {response.status_code} redirect; verify official employer source")


def request_json(session, url, params):
    """Use the existing session/retry policy, but refuse native redirects."""
    native = native_api(url)
    kwargs = {"allow_redirects": False} if native else {}
    response = session.get(url, params=params, timeout=30, **kwargs)
    if native:
        reject_redirect(response)
    response.raise_for_status()
    return response.json()


def listing_identity(url):
    """Recognize explicit ATS board slugs, not guessed employer custom domains."""
    parsed = urlsplit(url)
    ats = LISTING_HOSTS.get(parsed.hostname)
    if not ats:
        return None
    parts = [unquote(part) for part in parsed.path.split("/") if part]
    if ats == "greenhouse" and parts[:2] == ["embed", "job_app"]:
        token = parse_qs(parsed.query).get("for", [])
        return (ats, token[0].casefold()) if len(token) == 1 and token[0] else None
    if ats == "greenhouse":
        if len(parts) < 3 or parts[1] != "jobs":
            return None
    elif len(parts) < 2:
        return None
    return ats, parts[0].casefold()


def guard_batch(batch, ats, token):
    """Withhold conflicting identity rows but retain usable same-source rows.

    Employer-hosted custom URLs need independent verification and cannot by
    themselves establish drift. Explicit mismatches invalidate completeness.
    """
    if ats not in NATIVE:
        return batch
    kept = []
    issues = Counter(getattr(batch, "issues", {}))
    for job in batch:
        explicit = listing_identity(job.url)
        if explicit is not None and explicit != (ats, token.casefold()):
            issues["source_identity_mismatch"] += 1
        else:
            kept.append(job)
    if issues["source_identity_mismatch"]:
        if not kept:
            raise SourceDrift("Native board listing identities conflict; verify official employer source")
        return BoardBatch(kept, issues)
    return batch


def classify(exc):
    """Map only known safe evidence to stable actionable reporting categories."""
    if isinstance(exc, SourceDrift):
        return "Source identity conflict", "Review official career page and configured board before migration"
    status = getattr(getattr(exc, "response", None), "status_code", None)
    if status in (404, 410):
        return "Board not found", "Verify official source; possible migration or removed board"
    if status in (401, 403):
        return "Access denied", "Review permissions; do not bypass"
    if status == 429:
        return "Rate limited", "Retry later without increasing request rate"
    if isinstance(status, int) and 500 <= status < 600:
        return "Provider unavailable", "Retry later; do not close missing jobs"
    return "Collection unconfirmed", "Inspect source and adapter; do not close missing jobs"


def safe_label(value):
    # Public run summaries contain employer labels only, never raw exception
    # text, URLs, board tokens, descriptions, or manually entered credentials.
    # Use text-only Markdown cells with inline control syntax neutralized.
    return "".join(ch if ch.isalnum() or ch in " .-&" else " " for ch in str(value))[:80].strip() or "Unknown"


def render_alerts(alerts):
    lines = ["## Employer source health alerts", "",
             "| Employer | Signal | Next action |", "| --- | --- | --- |"]
    for employer, signal, action in sorted(set(alerts)):
        lines.append(f"| {safe_label(employer)} | {signal} | {action} |")
    if not alerts:
        lines.append("| — | No recorded source alerts | Not independent proof of complete coverage |")
    lines.extend(["", "Signals are not proof of a migration, vacancy, or public source approval. "
                  "No extra network requests or automatic source activation.", ""])
    return "\n".join(lines)
