"""Bounded read-only benchmarks. No private records or credentials in output."""
import argparse
import json
import math
import statistics
import time
from datetime import datetime, timezone
from unittest.mock import patch

from fastapi import Response
from website import server

PAGE_SIZE = 20
FIXTURE_SIZE = 5000
MAX_PAGE_BYTES = 250_000
MAX_PAGE_RATIO = 0.05


def measure(label, fn, n):
    times = []
    result = None
    for _ in range(n):
        start = time.perf_counter()
        result = fn()
        times.append((time.perf_counter()-start)*1000)
    p95 = sorted(times)[math.ceil(.95*len(times))-1]
    print(f"{label}: n={n}, median={statistics.median(times):.1f} ms, p95={p95:.1f} ms, max={max(times):.1f} ms", flush=True)
    return result


def query(*, saved=False, limit=PAGE_SIZE, offset=0, q="", sort="default", refresh=False):
    # Explicitly supply FastAPI Query defaults when calling a handler directly.
    response = Response()
    result = server.jobs(response, saved=saved, user="benchmark", limit=limit,
                         offset=offset, q=q, company="", location="", status="",
                         sort=sort, refresh=refresh)
    return result, response.headers["X-Tracker-Cache"]


def keys(rows):
    return {(r.get("company"), r.get("job_key"), r.get("tracking_status", "")) for r in rows}


def synthetic_rows():
    today = datetime.now(timezone.utc).date().isoformat()
    return [(f"Company {i%50:02}", i+2, {
        "company": f"Company {i%50:02}", "job_key": f"fixture-{i}",
        "title": "Software Engineer", "location": f"City {i%10}",
        "status": "Active", "posted_date": today, "match_score": str(i%100),
        "tracking_status": "Interested" if i%10 == 0 else "New",
        "description": "Synthetic job description. "*20,
    }) for i in range(FIXTURE_SIZE)]


def payload_bytes(result):
    return len(json.dumps(result, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def synthetic():
    """Offline deterministic budgets, with diagnostic (not gating) wall-clock timings."""
    raw = synthetic_rows()
    # Isolate the cache and both external sources; no credentials or network calls.
    with patch.object(server, "_cache", {}), \
         patch.object(server, "mirror_company_rows", return_value=raw) as mirror, \
         patch.object(server.sheet, "connect") as connect, \
         patch.object(server, "company_rows", return_value=raw) as sheets:
        first, state = measure("Synthetic cold browse page", lambda: query(q="engineer", sort="score"), 1)
        require(state == "miss" and first["total"] == FIXTURE_SIZE, "Cold browse result invalid")
        require(len(first["rows"]) == PAGE_SIZE, "Page size regression")
        index = server._cache["jobs"][2]
        cached, state = measure("Synthetic warm browse page", lambda: query(q="engineer", sort="score", offset=PAGE_SIZE), 20)
        require(state == "hit" and mirror.call_count == 1, "Warm page re-read source")
        require(len(index.queries) == 1 and server._cache["jobs"][2] is index, "Pagination rebuilt query index")
        expected = sorted((r for _, _, r in raw), key=server.job_score, reverse=True)
        require(first["rows"]+cached["rows"] == expected[:2*PAGE_SIZE], "Filter/sort pagination regression")
        legacy, _ = query(limit=None)
        paged_size, full_size = payload_bytes(first), payload_bytes(legacy)
        require(paged_size <= MAX_PAGE_BYTES and paged_size <= full_size*MAX_PAGE_RATIO, "Paginated payload budget exceeded")
        print(f"Synthetic JSON payload: page={paged_size} bytes, full={full_size} bytes, page/full={paged_size/full_size:.2%}")
        for i in range(12):
            query(q=f"City {i}")
        require(len(index.queries) <= index.QUERY_LIMIT, "Query cache growth regression")
        require(mirror.call_count == 1 and connect.call_count == 0, "Cached searches performed external reads")
        # Make the authoritative source observably newer than the cached mirror.
        company, row_number, row = raw[0]
        sheets.return_value = [(company, row_number, {**row, "title": "Software Engineer II"}), *raw[1:]]
        refreshed, state = measure("Synthetic explicit refresh", lambda: query(refresh=True), 1)
        require(state == "bypass" and refreshed["source"] == "sheets" and refreshed["total"] == FIXTURE_SIZE,
                "Refresh did not read authoritative source")
        require(mirror.call_count == 1 and sheets.call_count == 1 and connect.call_count == 1,
                "Refresh did not bypass mirror or performed duplicate reads")
        require(refreshed["rows"][0]["title"] == "Software Engineer II" and server._cache["jobs"][2] is not index,
                "Refresh reused stale data or query index")
        warm, state = query()
        require(state == "hit" and warm["rows"] == refreshed["rows"] and sheets.call_count == 1
                and mirror.call_count == 1 and connect.call_count == 1,
                "Warm page after refresh performed external reads or lost refreshed data")
        for _ in range(2):
            saved, state = query(saved=True)
            require(state == "bypass" and saved["total"] == FIXTURE_SIZE//10, "Saved Jobs correctness regression")
        require(sheets.call_count == 3 and connect.call_count == 3 and mirror.call_count == 1 and "saved" not in server._cache, "Mutable reads cached or mirror accessed")
        print("PASS: payload size, query reuse, bounded cache, explicit refresh and mutable-read budgets.")
        return {"page_bytes": paged_size, "full_bytes": full_size}


def live():
    today = datetime.now(timezone.utc).date()
    mirror = measure("PostgreSQL snapshot read", server.mirror_company_rows, 5)
    sheets = measure("Google Sheets read", lambda: server.company_rows(server.sheet.connect()), 2)
    if mirror is None:
        print("Mirror unavailable or incomplete; database speed comparison not valid.")
    else:
        # Saved Jobs deliberately reads Sheets, so only compare Browse eligibility.
        a = keys(server.browse_rows(mirror, today))
        b = keys(server.browse_rows(sheets, today))
        print(f"Browse parity: mirror={len(a)}, sheets={len(b)}, differences={len(a^b)}")
    server._cache.clear()
    result, state = measure("Browse cold paginated handler", query, 1)
    print(f"Source={result['source']}; cache={state}; page records={len(result['rows'])}; JSON bytes={payload_bytes(result)}")
    _, state = measure("Browse warm paginated handler", lambda: query(offset=PAGE_SIZE), 10)
    print(f"Cache={state}")
    result, state = measure("Saved Jobs uncached handler", lambda: query(saved=True), 2)
    print(f"Source={result['source']}; cache={state}; page records={len(result['rows'])}")
    server._cache.clear()
    result = measure("Top Matches uncached API handler", lambda: server.get_view("matches", Response(), user="benchmark"), 1)
    print(f"Source={result['source']}; records={len(result['rows'])}; JSON bytes={payload_bytes(result)}")
    measure("Top Matches cached API handler", lambda: server.get_view("matches", Response(), user="benchmark"), 10)
    print("Handler timings exclude browser, network and authentication overhead. JSON sizes are uncompressed.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic", action="store_true", help="Offline synthetic data; enforce budgets")
    args = parser.parse_args()
    if args.synthetic:
        synthetic()
    else:
        live()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        # Live errors can contain secret connection URLs or private data.
        print("Benchmark failed:", type(exc).__name__)
        raise SystemExit(1) from None
