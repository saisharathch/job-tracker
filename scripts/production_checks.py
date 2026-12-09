"""Public-only smoke tests and aggregate scheduled-run freshness, no private data."""
import json
import os
import time
from datetime import datetime, timezone
from urllib.request import Request, urlopen
from urllib.error import HTTPError

SITE = "https://job-tracker-ekl.pages.dev"
API = "https://api.github.com/repos/saisharathch/job-tracker"


def read(url, token=None, timeout=25):
    headers = {"User-Agent": "job-tracker-health-check", "Accept": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    try:
        with urlopen(Request(url, headers=headers), timeout=timeout) as result:
            return result.status, result.headers.get("Content-Type", ""), result.read(131072)
    except HTTPError as error:
        return error.code, error.headers.get("Content-Type", ""), b""


def check(label, predicate, attempts=3):
    start = time.monotonic()
    for attempt in range(attempts):
        try:
            if predicate():
                return label, True, round(time.monotonic() - start, 1)
        except Exception:
            pass
        if attempt + 1 < attempts:
            time.sleep(10)
    return label, False, round(time.monotonic() - start, 1)


def shell():
    code, kind, body = read(SITE + "/")
    return code == 200 and "text/html" in kind and b"Job Tracker" in body


def health():
    code, kind, body = read(SITE + "/api/health")
    return code == 200 and "json" in kind and json.loads(body).get("status") == "ok"


def private_gate():
    code, kind, _ = read(SITE + "/api/jobs?limit=1")
    return code in (401, 403) and "json" in kind


def collector_fresh(token):
    if not token:
        return False
    code, _, body = read(API + "/actions/workflows/ats.yml/runs?status=success&per_page=5", token)
    if code != 200:
        return False
    runs = json.loads(body).get("workflow_runs", [])
    for run in runs:
        stamp = datetime.fromisoformat(run["updated_at"].replace("Z", "+00:00"))
        if (datetime.now(timezone.utc) - stamp).total_seconds() > 8 * 3600:
            continue
        # A successful collection alone does not prove the optional mirror ran.
        code, _, raw = read(API + f"/actions/runs/{int(run['id'])}/jobs", token)
        if code != 200:
            continue
        for job in json.loads(raw).get("jobs", []):
            if job.get("conclusion") == "success" and any(
                step.get("name") == "Import and validate Sheets snapshots" and step.get("conclusion") == "success"
                for step in job.get("steps", [])
            ):
                return True
    return False


def main():
    results = [check("Cloudflare Pages shell", shell), check("API liveness", health),
               check("Unauthenticated jobs denied", private_gate)]
    if os.getenv("CHECK_COLLECTION") == "true":
        results.append(check("Recent successful collector & mirror import (8h)", lambda: collector_fresh(os.getenv("GH_TOKEN")), 1))
    lines = ["## Production health (public endpoints; no private records)", "", "| Check | Result | Seconds |", "| --- | --- | --- |"]
    for label, ok, elapsed in results:
        lines.append(f"| {label} | {'PASS' if ok else 'FAIL'} | {elapsed} |")
    summary = "\n".join(lines) + "\n"
    print(summary)
    if path := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as out:
            out.write(summary)
    if not all(result[1] for result in results):
        raise SystemExit("One or more production checks failed; see summary.")


if __name__ == "__main__":
    main()
