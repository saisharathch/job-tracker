"""Offline allowlist checks for the standalone public deployment output."""
import json
from pathlib import Path

ROOT = Path("website/frontend/public-board/dist")
REQUIRED = {"index.html", "jobs.json", "_headers", "robots.txt"}
PUBLIC_FIELDS = {"id", "company", "title", "location", "posted_date", "last_seen_at",
                 "job_url", "careers_url", "remote", "employment_type", "salary"}


def check(root=ROOT):
    files = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
    if not REQUIRED.issubset(files) or any(
        f not in REQUIRED and not (f.startswith("assets/") and Path(f).suffix in {".js", ".css"})
        for f in files
    ):
        raise ValueError("Unexpected public build files")
    raw = (root / "jobs.json").read_bytes()
    if len(raw) > 2_000_000:
        raise ValueError("Public data budget exceeded")
    data = json.loads(raw)
    if set(data) != {"version", "generated_at", "jobs"} or data["version"] != 1 or not isinstance(data["jobs"], list):
        raise ValueError("Unexpected public JSON schema")
    if len(data["jobs"]) > 5000 or any(not isinstance(j, dict) or set(j) != PUBLIC_FIELDS for j in data["jobs"]):
        raise ValueError("Unexpected public listing fields")
    if data["generated_at"] is None and data["jobs"]:
        raise ValueError("Placeholder cannot contain jobs")
    js = sum((root / f).stat().st_size for f in files if f.endswith(".js"))
    if not 0 < js <= 350_000:
        raise ValueError("Public JS budget exceeded")
    print(f"Public build: {len(files)} files; {js} JS bytes; {len(data['jobs'])} public listings")


if __name__ == "__main__":
    check()
