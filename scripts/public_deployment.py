"""Fail-closed Cloudflare Pages preflight and public deployment readback."""
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from scripts.check_public_build import ROOT, check
from scripts.public_company_pages import page_files
from tracker.public_board import CONFIG, load_sources, review_current

PROJECT = "job-tracker-public"
ACCOUNT_RE = re.compile(r"[a-fA-F0-9]{32}")
SUBDOMAIN_RE = re.compile(r"job-tracker-public(?:-[a-z0-9]+)*\.pages\.dev")
MAX_BYTES = 2_000_000
ATTEMPTS = 4


class DeploymentError(Exception):
    """Safe, operator-facing failure; never include raw upstream responses."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def read(url, token=None, limit=MAX_BYTES):
    headers = {"User-Agent": "job-tracker-deployment-check/1.0", "Cache-Control": "no-cache"}
    if token:
        headers["Authorization"] = "Bearer " + token
    request = Request(url, headers=headers)
    try:
        with build_opener(NoRedirect()).open(request, timeout=8) as response:
            content = response.read(limit + 1)
            if response.status != 200 or len(content) > limit:
                raise DeploymentError("Unexpected HTTP status or response size")
            return content, response.headers
    except HTTPError as exc:
        raise DeploymentError(f"HTTP {exc.code}") from None
    except (URLError, OSError, ValueError):
        raise DeploymentError("Connection or response unavailable") from None


def project_url(account, token, fetch=read):
    if not ACCOUNT_RE.fullmatch(account or "") or not token:
        raise DeploymentError("Configure a valid PUBLIC_BOARD_CLOUDFLARE_ACCOUNT_ID and PUBLIC_BOARD_CLOUDFLARE_TOKEN")
    endpoint = f"https://api.cloudflare.com/client/v4/accounts/{account}/pages/projects/{PROJECT}"
    try:
        data = json.loads(fetch(endpoint, token=token)[0])
    except DeploymentError as exc:
        raise DeploymentError(f"Cloudflare project check failed ({exc}); verify project name, account and token permission") from None
    except (TypeError, ValueError):
        raise DeploymentError("Cloudflare project response was invalid") from None
    project = data.get("result") if isinstance(data, dict) and data.get("success") is True else None
    if not isinstance(project, dict) or project.get("name") != PROJECT:
        raise DeploymentError("Cloudflare did not confirm the dedicated public project")
    if project.get("production_branch") != "main":
        raise DeploymentError("Public Pages production branch must be main")
    if project.get("source"):
        raise DeploymentError("Public Pages project must use Direct Upload, not automatic Git builds")
    host = project.get("subdomain")
    if not isinstance(host, str) or not SUBDOMAIN_RE.fullmatch(host):
        raise DeploymentError("Cloudflare returned an unexpected public project hostname")
    return "https://" + host


def preflight(env, fetch=read, config=CONFIG):
    enabled = env.get("PUBLIC_ENABLED") == "true"
    dry = env.get("DRY_RUN") == "true"
    listings = env.get("LISTINGS_ENABLED") == "true"
    if not enabled and not dry:
        return False, "", "Public deployment is disabled. Set PUBLIC_BOARD_ENABLED=true, or run the readiness check."
    if env.get("DIRECTORY_AUTO") == "true" and listings:
        return False, "", "Automatic directory release skipped: approved listing mode uses the successful collector."
    if listings:
        if env.get("SHEETS_CONFIGURED") != "true":
            raise DeploymentError("Listing mode requires configured Sheets credentials")
        try:
            approved = load_sources(json.loads(config.read_text(encoding="utf-8")))
        except (OSError, TypeError, ValueError):
            raise DeploymentError("Listing mode requires a valid nonempty reviewed public employer source list") from None
        today = datetime.now(timezone.utc).date()
        current = sum(review_current(entry["review"], today) for entry in approved.values())
        mode = f"Listing configuration ({len(approved)} recorded sources; {current} current reviews)"
    else:
        mode = "Directory only (no private Sheets access)"
    url = project_url(env.get("CLOUDFLARE_ACCOUNT_ID"), env.get("CLOUDFLARE_API_TOKEN"), fetch)
    return enabled and not dry, url, f"Readiness passed. Mode: {mode}. Public project: {url}. " + (
        "No deployment requested." if dry else "Production deployment authorized by repository configuration.")


def verification_files(root):
    # Validate the local build allowlist before comparing exact served bytes.
    check(root)
    if not (root / "release.json").is_file():
        raise DeploymentError("Public production release marker is missing")
    files = [("index.html", "/"), ("jobs.json", "/jobs.json"), ("robots.txt", "/robots.txt"),
             ("release.json", "/release.json"), ("manifest.webmanifest", "/manifest.webmanifest"), ("icon-192.png", "/icon-192.png"),
             ("icon-512.png", "/icon-512.png")]
    if (root / "sitemap.xml").is_file():
        files.append(("sitemap.xml", "/sitemap.xml"))
    files += [(p.relative_to(root).as_posix(), "/" + p.relative_to(root).as_posix())
              for p in sorted((root / "assets").rglob("*")) if p.is_file()]
    files += [(name, "/" + name.removesuffix("index.html")) for name in sorted(page_files())]
    if any(not re.fullmatch(r"/[A-Za-z0-9._/-]*", path) for _, path in files):
        raise DeploymentError("Unexpected public asset path")
    if len(files) > 20 + len(page_files()):
        raise DeploymentError("Public asset count exceeds verification budget")
    return files


def verify(url, root=ROOT, fetch=read, pause=time.sleep):
    if not isinstance(url, str) or not url.startswith("https://") or not SUBDOMAIN_RE.fullmatch(url[8:]):
        raise DeploymentError("Unexpected production verification URL")
    files = verification_files(root)
    auth_headers = (root / "_headers").read_text(encoding="utf-8")
    auth_policy = next((line.strip().split(": ", 1)[1] for line in auth_headers.splitlines()
                        if line.strip().startswith("Content-Security-Policy: ")
                        and "frame-src https://" in line), None)
    expected = [(path, hashlib.sha256((root / name).read_bytes()).hexdigest()) for name, path in files]
    for attempt in range(ATTEMPTS):
        try:
            for path, digest in expected:
                # No credentials are sent to the public origin. Unique cache key for each artifact.
                body, headers = fetch(url + path + "?release=" + digest[:16])
                if hashlib.sha256(body).hexdigest() != digest:
                    raise DeploymentError("Deployed files do not match the validated build")
                if path == "/" and auth_policy:
                    if (headers.get("Cross-Origin-Opener-Policy", "").lower() != "same-origin-allow-popups"
                            or headers.get("Content-Security-Policy", "").strip() != auth_policy):
                        raise DeploymentError("Public authentication security headers do not match the validated build")
                if (path == "/" or path.startswith("/companies/")) and (headers.get("X-Content-Type-Options", "").lower() != "nosniff"
                                     or "frame-ancestors 'none'" not in headers.get("Content-Security-Policy", "")):
                    raise DeploymentError("Required public security headers are missing")
            return len(expected)
        except DeploymentError:
            if attempt == ATTEMPTS - 1:
                raise
            pause(5)


def summary(message):
    print(message, flush=True)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as handle:
            handle.write("\n### Public board deployment\n\n" + message + "\n")


def main():
    try:
        if len(sys.argv) != 2 or sys.argv[1] not in ("preflight", "verify"):
            raise DeploymentError("Use preflight or verify")
        if sys.argv[1] == "preflight":
            deploy, url, message = preflight(os.environ)
            summary(message)
            if path := os.environ.get("GITHUB_OUTPUT"):
                with open(path, "a", encoding="utf-8") as handle:
                    handle.write(f"deploy={str(deploy).lower()}\nurl={url}\n")
        else:
            url = os.environ.get("PUBLIC_BOARD_URL", "")
            count = verify(url)
            revision = json.loads((ROOT / "release.json").read_text(encoding="utf-8"))["revision"]
            summary(f"Verified {count} production files and required security headers. Revision: {revision}. Live URL: {url}")
    except DeploymentError as exc:
        summary("Deployment check failed: " + str(exc))
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
