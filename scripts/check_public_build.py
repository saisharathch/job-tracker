"""Offline allowlist checks for the standalone public deployment output."""
import json
import re
from pathlib import Path
from tracker.matcher import TECH
from scripts.public_release import validate_release
from scripts.public_company_pages import page_files, validate_pages

ROOT = Path("website/frontend/public-board/dist")
REQUIRED = {"index.html", "jobs.json", "_headers", "robots.txt", "manifest.webmanifest",
            "icon-192.png", "icon-512.png"}
OPTIONAL = {"sitemap.xml", "release.json"}
PUBLIC_FIELDS = {"id", "company", "title", "location", "posted_date", "last_seen_at",
                 "job_url", "careers_url", "remote", "employment_type", "salary"}
V2_FIELDS = PUBLIC_FIELDS | {"skills", "sponsorship", "level"}


def validate_snapshot(data):
    if (not isinstance(data, dict) or set(data) != {"version", "generated_at", "jobs"}
            or type(data["version"]) is not int or data["version"] not in (1, 2)
            or not isinstance(data["jobs"], list)):
        raise ValueError("Unexpected public JSON schema")
    fields = V2_FIELDS if data["version"] == 2 else PUBLIC_FIELDS
    if len(data["jobs"]) > 5000 or any(not isinstance(j, dict) or set(j) != fields for j in data["jobs"]):
        raise ValueError("Unexpected public listing fields")
    if data["version"] == 2:
        for j in data["jobs"]:
            if (not isinstance(j["skills"], list) or len(j["skills"]) > len(TECH)
                    or any(not isinstance(s, str) or s not in TECH for s in j["skills"])
                    or len(set(j["skills"])) != len(j["skills"])
                    or j["sponsorship"] not in ("", "stated", "unavailable")
                    or j["level"] not in ("", "Intern", "Junior", "Senior", "Staff", "Lead", "Principal")):
                raise ValueError("Unexpected public evidence")
    if data["generated_at"] is None and data["jobs"]:
        raise ValueError("Placeholder cannot contain jobs")
    return data


def check(root=ROOT):
    files = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    pages = page_files()
    if not REQUIRED.issubset(files) or any(
        f not in REQUIRED | OPTIONAL | pages and not (f.startswith("assets/") and Path(f).suffix in {".js", ".css"})
        for f in files
    ):
        raise ValueError("Unexpected public build files")
    if files & pages or "release.json" in files or "sitemap.xml" in files:
        validate_pages(root, files)
    raw = (root / "jobs.json").read_bytes()
    if len(raw) > 2_000_000:
        raise ValueError("Public data budget exceeded")
    data = validate_snapshot(json.loads(raw))
    if "release.json" in files:
        marker = validate_release(json.loads((root / "release.json").read_text(encoding="utf-8")))
        if (marker["mode"] != ("listings" if data["generated_at"] is not None else "directory")
                or marker["indexing"] != ("sitemap.xml" in files)):
            raise ValueError("Public release modes do not match validated build")
    js = sum((root / f).stat().st_size for f in files if f.endswith(".js"))
    cloud = "https://firestore.googleapis.com" in (root / "_headers").read_text(encoding="utf-8")
    if cloud:
        # An explicitly enabled workspace may include deferred Firebase Auth and
        # Firestore Lite chunks. Keep the initial homepage separate and bounded.
        html = (root / "index.html").read_text(encoding="utf-8")
        entry = re.findall(r'<script type="module" crossorigin src="/(assets/[A-Za-z0-9._-]+\.js)"', html)
        if len(entry) != 1 or entry[0] not in files or (root / entry[0]).stat().st_size > 220_000:
            raise ValueError("Public startup JS budget exceeded")
    if not 0 < js <= (550_000 if cloud else 350_000):
        raise ValueError("Public JS budget exceeded")
    print(f"Public build: {len(files)} files; {js} JS bytes; {len(data['jobs'])} public listings")


if __name__ == "__main__":
    check()
