"""Deterministic production asset budget (raw bytes, not network latency)."""
from pathlib import Path
import os

assets = Path("website/frontend/dist/assets")
files = list(assets.glob("*.js"))
if not files:
    raise SystemExit("No built JavaScript found")
total = sum(p.stat().st_size for p in files)
largest = max(p.stat().st_size for p in files)
message = f"JavaScript total: {total:,} bytes (limit 1,500,000); largest chunk: {largest:,} (limit 750,000)"
print(message)
if path := os.getenv("GITHUB_STEP_SUMMARY"):
    with open(path, "a", encoding="utf-8") as f:
        f.write("## Frontend bundle budget\n\n" + message + "\n")
if total > 1_500_000 or largest > 750_000:
    raise SystemExit("Frontend asset budget exceeded")
