"""Read-only benchmark. Output contains timings/counts, never private records."""
import statistics
import time
from datetime import datetime,timezone
from fastapi import Response
from website import server

def measure(label,fn,n):
    times=[]; result=None
    for _ in range(n):
        start=time.perf_counter()
        result=fn()
        times.append((time.perf_counter()-start)*1000)
    print(f"{label}: n={n}, median={statistics.median(times):.1f} ms, min={min(times):.1f} ms, max={max(times):.1f} ms",flush=True)
    return result

def keys(rows):
    return {(r.get("company"),r.get("job_key"),r.get("tracking_status","")) for r in rows}

def main():
    today=datetime.now(timezone.utc).date()
    mirror=measure("PostgreSQL snapshot read",server.mirror_company_rows,5)
    live=measure("Google Sheets read",lambda:server.company_rows(server.sheet.connect()),2)
    if mirror is None:
        print("Mirror unavailable or incomplete; database speed comparison not valid.")
    else:
        for saved in (False,True):
            a=keys(server.browse_rows(mirror,today,saved))
            b=keys(server.browse_rows(live,today,saved))
            print(f"{'Saved' if saved else 'Browse'} parity: mirror={len(a)}, sheets={len(b)}, differences={len(a^b)}")
    for saved in (False,True):
        label="Saved" if saved else "Browse"
        server._cache.clear()
        result=measure(label+" uncached API handler",lambda:server.jobs(Response(),saved=saved,user="benchmark"),1)
        print(f"Source={result['source']}; records={len(result['rows'])}")
        measure(label+" cached API handler",lambda:server.jobs(Response(),saved=saved,user="benchmark"),10)
    server._cache.clear()
    result=measure("Top Matches uncached API handler",lambda:server.get_view("matches",Response(),user="benchmark"),1)
    print(f"Source={result['source']}; records={len(result['rows'])}")
    measure("Top Matches cached API handler",lambda:server.get_view("matches",Response(),user="benchmark"),10)
    print("Handler timings exclude browser, network and authentication overhead.")

if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        print("Benchmark failed:",type(exc).__name__)
        raise SystemExit(1) from None
