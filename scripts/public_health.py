"""Credential-free production smoke check; no private API or Render wakeups."""
import json
import os
from datetime import datetime, timezone, timedelta
from scripts.check_public_build import validate_snapshot
from scripts.public_deployment import SUBDOMAIN_RE, read, DeploymentError
from scripts.public_release import validate_release


def check_live(url, listings, indexing, fetch=read, now=None):
    if not url.startswith("https://") or not SUBDOMAIN_RE.fullmatch(url[8:]):
        raise DeploymentError("Unexpected public health URL")
    now = now or datetime.now(timezone.utc)
    html, headers = fetch(url + "/")
    if b"Job Tracker" not in html or "frame-ancestors 'none'" not in headers.get("Content-Security-Policy", ""):
        raise DeploymentError("Public page or security headers unavailable")
    try:
        data = validate_snapshot(json.loads(fetch(url + "/jobs.json")[0]))
        generated = data["generated_at"]
        if listings:
            stamp = datetime.fromisoformat(generated)
            if not stamp.tzinfo or not timedelta(0) <= now - stamp <= timedelta(hours=8):
                raise ValueError("stale")
        elif data["jobs"] or generated is not None:
            raise ValueError("directory mode is not deployed")
    except (ValueError, TypeError, KeyError, OverflowError):
        raise DeploymentError("Public snapshot invalid or not current for configured mode") from None
    robots = fetch(url + "/robots.txt")[0]
    if indexing:
        if b"index,follow" not in html or b"Allow: /" not in robots or url.encode() not in fetch(url + "/sitemap.xml")[0]:
            raise DeploymentError("Public indexing configuration not deployed")
    elif b"noindex,nofollow" not in html or b"Disallow: /" not in robots:
        raise DeploymentError("Public indexing opt-out not deployed")
    manifest = json.loads(fetch(url + "/manifest.webmanifest")[0])
    if manifest.get("start_url") != "/" or manifest.get("scope") != "/":
        raise DeploymentError("Public app manifest mismatch")
    try:
        release = validate_release(json.loads(fetch(url + "/release.json")[0]))
        if release["mode"] != ("listings" if listings else "directory") or release["indexing"] != indexing:
            raise ValueError("release mode")
    except (ValueError, TypeError):
        raise DeploymentError("Public release revision or configured mode mismatch") from None
    return (f"Public homepage, security headers, snapshot and indexing mode verified; "
            f"{len(data['jobs'])} catalog records. Revision: {release['revision']}.")


if __name__ == "__main__":
    try:
        message = check_live(os.environ.get("PUBLIC_BOARD_URL", "https://job-tracker-public.pages.dev"),
                             os.environ.get("LISTINGS_ENABLED") == "true", os.environ.get("INDEXING_ENABLED") == "true")
    except (DeploymentError, ValueError, TypeError) as exc:
        print("Public health check failed:", str(exc) if isinstance(exc, DeploymentError) else "Invalid response")
        raise SystemExit(1) from None
    print(message)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as out:
            out.write("### Public health check\n\n" + message + "\n")
