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


def recent_mirror(run, token, now):
    # A known partial collection may fail overall while its independent
    # private mirror commits successfully. Require actual successful import
    # step evidence, not parent workflow success or fresh timestamps alone.
    if run.get("status") != "completed" or run.get("conclusion") not in ("success", "failure"):
        return False
    try:
        stamp = datetime.fromisoformat(run["updated_at"].replace("Z", "+00:00"))
        age = (now - stamp).total_seconds()
        if not 0 <= age <= 8 * 3600:
            return False
        run_id = int(run["id"])
    except (KeyError, TypeError, ValueError, OverflowError):
        return False
    code, _, raw = read(API + f"/actions/runs/{run_id}/jobs", token)
    if code != 200:
        return False
    for job in json.loads(raw).get("jobs", []):
        if job.get("conclusion") != "success":
            continue
        for step in job.get("steps", []):
            if step.get("name") != "Import and validate Sheets snapshots" or step.get("conclusion") != "success":
                continue
            # A rerun can update an old run without replaying the mirror.
            # Prefer actual step completion; otherwise use the conservative
            # original run creation time, never the later updated_at alone.
            try:
                completed = step.get("completed_at") or run["created_at"]
                stamp = datetime.fromisoformat(completed.replace("Z", "+00:00"))
                if 0 <= (now - stamp).total_seconds() <= 8 * 3600:
                    return True
            except (KeyError, TypeError, ValueError, AttributeError):
                continue
    return False


def collector_status(token, run_id=None):
    """Return latest completed collection success and recent mirror evidence separately.

    Event-triggered checks are scoped to the actual completed run; daily checks
    use only completed main-branch runs. No private database reads are performed.
    """
    if not token:
        return False, False
    now = datetime.now(timezone.utc)
    if run_id:
        code, _, body = read(API + f"/actions/runs/{int(run_id)}", token)
        runs = [json.loads(body)] if code == 200 else []
    else:
        code, _, body = read(API + "/actions/workflows/ats.yml/runs?branch=main&status=completed&per_page=5", token)
        runs = json.loads(body).get("workflow_runs", []) if code == 200 else []
    runs = [run for run in runs if run.get("head_branch") == "main"
            and run.get("status") == "completed"
            and (not run_id or run.get("path") == ".github/workflows/ats.yml")]
    if not runs:
        return False, False
    latest_ok = runs[0].get("conclusion") == "success"
    return latest_ok, any(recent_mirror(run, token, now) for run in runs)


def collector_results():
    start = time.monotonic()
    try:
        latest, mirror = collector_status(os.getenv("GH_TOKEN"), os.getenv("COLLECTION_RUN_ID"))
    except Exception:
        latest, mirror = False, False
    elapsed = round(time.monotonic() - start, 1)
    return [
        ("Latest checked collection succeeded", latest, elapsed),
        ("Successful mirror import within 8h", mirror, elapsed),
    ]


def main():
    results = []
    if os.getenv("CHECK_PUBLIC", "true") == "true":
        results.extend([check("Cloudflare Pages shell", shell), check("API liveness", health),
                        check("Unauthenticated jobs denied", private_gate)])
    if os.getenv("CHECK_COLLECTION") == "true":
        results.extend(collector_results())
    if not results:
        raise SystemExit("No production checks selected.")
    lines = ["## Production health (public endpoints and/or workflow metadata; no private records)", "", "| Check | Result | Seconds |", "| --- | --- | --- |"]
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
