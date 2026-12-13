"""Publish a minimal, non-sensitive revision marker for deployment verification.

Only the checked-out Git revision and public mode are written; no credentials,
run metadata, clock-dependent timestamp, application data, or private paths.
"""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path("website/frontend/public-board/dist")


def validate_release(value):
    if (not isinstance(value, dict) or set(value) != {"version", "revision", "mode", "indexing"}
            or type(value["version"]) is not int or value["version"] != 1
            or not isinstance(value["revision"], str) or not re.fullmatch(r"[a-f0-9]{40}", value["revision"])
            or value["mode"] not in ("directory", "listings") or type(value["indexing"]) is not bool):
        raise ValueError("Unexpected public release metadata")
    return value


def stamp(root, revision, listings, indexing):
    marker = validate_release({"version": 1, "revision": revision,
                               "mode": "listings" if listings else "directory", "indexing": indexing})
    # No public snapshot may be stamped with an incorrect configured mode.
    data = json.loads((root / "jobs.json").read_text(encoding="utf-8"))
    if bool(data["generated_at"] is not None) != listings or (not listings and data["jobs"]):
        raise ValueError("Public release mode does not agree with snapshot")
    if (root / "sitemap.xml").is_file() != indexing:
        raise ValueError("Public release indexing mode does not agree with sitemap")
    (root / "release.json").write_text(json.dumps(marker, separators=(",", ":")) + "\n", encoding="utf-8")
    return marker


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Provide the actual checked-out Git revision")
    marker = stamp(ROOT, sys.argv[1], os.environ.get("LISTINGS_ENABLED") == "true",
                   os.environ.get("INDEXING_ENABLED") == "true")
    print(f"Public release {marker['revision']} ({marker['mode']})")
