"""Optional PostgreSQL shadow import. Never writes to Google Sheets."""
import hashlib
import json
import os
import time
from tracker.snapshot_reads import edge_matches
from tracker import sheet, application_management as am

LIMIT=200*1024*1024

def connect():
    import psycopg
    from urllib.parse import urlsplit, parse_qs
    url=os.environ["DATABASE_URL"]
    mode=parse_qs(urlsplit(url).query).get("sslmode",["require"])[0]
    if mode not in ("require","verify-ca","verify-full"):
        raise ValueError("TLS required")
    from psycopg.conninfo import conninfo_to_dict
    config=conninfo_to_dict(url)
    if config.get("user")!="postgres.qyptshdvfhmbrzdqpdax" or config.get("dbname")!="postgres" or not config.get("password"):
        raise ValueError("Unexpected database identity or missing password")
    return psycopg.connect(host="aws-1-us-west-2.pooler.supabase.com",port=5432,
                           dbname="postgres",user=config["user"],password=config["password"],
                           sslmode=mode,connect_timeout=15)

def diagnose_connection():
    """Compare only non-secret connection metadata and report fixed labels."""
    import socket
    from psycopg.conninfo import conninfo_to_dict
    from urllib.parse import urlsplit
    expected_host="aws-1-us-west-2.pooler.supabase.com"
    expected_user="postgres.qyptshdvfhmbrzdqpdax"
    url=os.environ.get("DATABASE_URL","")
    if not url:
        print("DATABASE_URL is missing.",flush=True)
        raise ValueError("Missing database configuration")
    try:
        parts=urlsplit(url)
        config=conninfo_to_dict(url)
        host=config.get("host","")
        port=int(config.get("port","5432"))
    except Exception:
        print("URI parsing failed: check password encoding and URI syntax.",flush=True)
        raise ValueError("Invalid database configuration") from None
    checks=[
        ("URI scheme",parts.scheme in ("postgresql","postgres")),
        ("Username matches Supabase screenshot",config.get("user")==expected_user),
        ("Session pooler port",port==5432),
        ("Database name",config.get("dbname")=="postgres"),
        ("Password present",bool(config.get("password"))),
        ("No password placeholder",config.get("password") not in ("YOUR_PASSWORD","[YOUR-PASSWORD]","YOUR-PASSWORD","[YOUR_PASSWORD]")),
        ("No surrounding whitespace",url==url.strip()),
        ("No host address override",not config.get("hostaddr")),
    ]
    print("Stored hostname matches approved pooler: "+("PASS" if host==expected_host else "MISMATCH; using approved pooler instead"),flush=True)
    for label,ok in checks:
        print(f"{label}: {'PASS' if ok else 'FAIL'}",flush=True)
    try:
        socket.getaddrinfo(expected_host,5432,socket.AF_INET,socket.SOCK_STREAM)
        print("Expected Supabase hostname IPv4 DNS: PASS",flush=True)
    except OSError:
        print("Expected Supabase hostname IPv4 DNS: FAIL",flush=True)
        raise ValueError("Expected hostname DNS failure") from None
    if not all(ok for _,ok in checks):
        raise ValueError("Connection metadata mismatch")
    try:
        with socket.create_connection((expected_host,5432),timeout=10):
            pass
        print("Pooler TCP port 5432: PASS",flush=True)
    except OSError:
        print("Pooler TCP port 5432: FAIL",flush=True)
        raise ValueError("Pooler TCP connectivity failure") from None
    print("Testing PostgreSQL TLS and authentication...",flush=True)

def connection_hint(exc):
    # Classify locally; never emit raw exception text, hostname, user or URI.
    message=str(exc).casefold()
    if "password authentication failed" in message or "invalid password" in message:
        return "Authentication failed: verify database password and URL encoding."
    if "tenant or user not found" in message or "tenant not found" in message:
        return "Pooler identity not found: recopy the Session pooler URI, including the project-specific username."
    if "could not translate host name" in message or "name or service not known" in message or "getaddrinfo" in message:
        return "DNS lookup failed: verify the Session pooler hostname."
    if "network is unreachable" in message or "no route to host" in message:
        return "Network unreachable: use the IPv4-compatible Session pooler rather than the direct database host."
    if "timeout" in message or "timed out" in message or "connection refused" in message:
        return "Connection timed out or refused: verify project is active, pooler host and port, and network restrictions."
    if "ssl" in message or "certificate" in message or "tls" in message:
        return "TLS connection failed: check SSL configuration."
    if "invalid uri" in message or "invalid percent" in message or "invalid connection option" in message or "invalid integer value" in message:
        return "Invalid database URI: recopy the URI and percent-encode special characters in the password."
    return "Database operation failed; verify pooler URI, project health and password."

def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()

SOURCE_BATCH=6

def source_values(sh):
    """Fetch small groups of sheets; preserve get_all_values' rectangular shape."""
    tabs=sh.worksheets()
    for offset in range(0,len(tabs),SOURCE_BATCH):
        chunk=tabs[offset:offset+SOURCE_BATCH]
        # Quote titles, including apostrophes and names that look like cell ranges.
        ranges=["'"+ws.title.replace("'","''")+"'" for ws in chunk]
        response=sh.values_batch_get(ranges,params={"valueRenderOption":"FORMATTED_VALUE","majorDimension":"ROWS"})
        entries=response.get("valueRanges",[])
        if len(entries)!=len(chunk):
            raise ValueError("Incomplete snapshot source batch")
        for ws,entry in zip(chunk,entries):
            returned=entry.get("range","").rsplit("!",1)[0]
            if returned.startswith("'") and returned.endswith("'"):
                returned=returned[1:-1].replace("''","'")
            if returned!=ws.title:
                raise ValueError("Unexpected snapshot source range")
            vals=entry.get("values")
            if not vals:
                # Preserve the prior library behavior for genuinely empty sheets.
                vals=ws.get_all_values()
            else:
                width=max(len(row) for row in vals)
                vals=[list(row)+[""]*(width-len(row)) for row in vals]
            yield ws.title,vals

def collect(sh):
    snapshots={};jobs={};apps={}
    for name,vals in source_values(sh):
        if not vals:continue
        headers,rows=vals[0],vals[1:]
        if name=="Application Tracker":
            if headers!=am.HEADERS:raise ValueError("Application schema mismatch")
            for raw in rows:
                if not any(raw):continue
                row=dict(zip(headers,raw));key=row.get("job_key")
                if not key or key in apps:raise ValueError("Missing or duplicate application key")
                apps[key]=row
        if sheet.company_headers(headers):
            for raw in rows:
                if not any(raw):continue
                row=dict(zip(headers,raw));key=(name,row.get("job_key"))
                if not key[1] or key in jobs:raise ValueError("Missing or duplicate company job key")
                jobs[key]=row
        snapshots[name]=(headers,rows)
    if "Application Tracker" not in snapshots or not jobs:raise ValueError("Incomplete source")
    return snapshots,jobs,apps

# Keep batches bounded on the free-tier database and retain validation of
# the actual stored JSON (not just the stored digest).
VALIDATION_BATCH=8

def upsert_jobs(cur, records):
    from psycopg.types.json import Jsonb
    cur.executemany("""insert into tracker_private.jobs(company,job_key,payload) values(%s,%s,%s)
        on conflict(company,job_key) do update set payload=excluded.payload,imported_at=now()
        where jobs.payload<>excluded.payload""",
        ((company,key,Jsonb(row)) for company,key,row in records))

def upsert_applications(cur, records):
    from psycopg.types.json import Jsonb
    cur.executemany("""insert into tracker_private.applications(job_key,payload) values(%s,%s)
        on conflict(job_key) do update set payload=excluded.payload,imported_at=now()
        where applications.payload<>excluded.payload""",
        ((key,Jsonb(row)) for key,row in records))

def write_snapshots(cur, snapshots):
    from psycopg.types.json import Jsonb
    cur.executemany("""insert into tracker_private.snapshots(sheet_name,headers,rows,row_count,digest)
        values(%s,%s,%s,%s,%s) on conflict(sheet_name) do update set
        headers=excluded.headers,rows=excluded.rows,row_count=excluded.row_count,
        digest=excluded.digest,imported_at=now()""",
        ((name,Jsonb(headers),Jsonb(rows),len(rows),digest([headers,rows]))
         for name,(headers,rows) in snapshots.items()))

def write_incremental_snapshots(cur, snapshots):
    """Reuse unchanged JSON, but include every current sheet in this generation."""
    cur.execute("select sheet_name,digest,row_count from tracker_private.snapshots")
    prior={name:(d,count) for name,d,count in cur.fetchall()}
    unchanged=[]
    changed={}
    for name,(headers,rows) in snapshots.items():
        if prior.get(name)==(digest([headers,rows]),len(rows)):
            unchanged.append(name)
        else:
            changed[name]=(headers,rows)
    if changed:
        write_snapshots(cur,changed)
    if unchanged:
        cur.execute("""update tracker_private.snapshots set imported_at=now()
            where sheet_name=any(%s)""",(unchanged,))
    return len(changed),len(unchanged)


def validate_snapshots(cur, snapshots):
    names=list(snapshots)
    for offset in range(0,len(names),VALIDATION_BATCH):
        chunk=names[offset:offset+VALIDATION_BATCH]
        cur.execute("""select sheet_name,headers,rows,row_count,digest
            from tracker_private.snapshots where sheet_name=any(%s)""",(chunk,))
        seen=set()
        for name,h,r,n,d in cur.fetchall():
            if name not in chunk or name in seen:
                raise ValueError("Snapshot validation failed")
            headers,rows=snapshots[name]
            if n!=len(rows) or d!=digest([h,r]) or d!=digest([headers,rows]):
                raise ValueError("Snapshot validation failed")
            seen.add(name)
        if seen!=set(chunk):
            raise ValueError("Snapshot validation failed")

def ensure_query_indexes(cur):
    # Small B-tree indexes for generation checks and sync history cleanup.
    # Called only by the scheduled importer, not on website startup.
    cur.execute("create index if not exists tracker_snapshots_generation on tracker_private.snapshots(imported_at)")
    cur.execute("create index if not exists tracker_sync_runs_completed on tracker_private.sync_runs(completed_at)")

def write_sync_summary(*, sheets, jobs, applications, payload_bytes, database_bytes, changed, reused, elapsed):
    """Append aggregate counts only, after the database transaction commits."""
    path=os.getenv("GITHUB_STEP_SUMMARY")
    if not path:return
    try:
        with open(path,"a",encoding="utf-8") as summary:
            summary.write(f"""## PostgreSQL shadow import — verified

| Check | Result |
| --- | ---: |
| Verified sheets | {sheets} |
| Job keys | {jobs} |
| Application keys | {applications} |
| Changed / reused snapshots | {changed} / {reused} |
| Source payload | {payload_bytes/1024**2:.1f} / {LIMIT/1024**2:.0f} MiB guard |
| Database before import | {database_bytes/1024**2:.1f} / 300 MiB guard |
| Import duration | {elapsed:.1f} s |

The transaction committed and snapshot validation passed. This is not employer posting time.
""")
    except OSError:
        print("Could not write optional workflow summary",flush=True)

EDGE_MATCHES_LIMIT=256*1024

def publish_edge_matches(cur,snapshots):
    """Optional singleton, updated in the same transaction as the generation."""
    from psycopg.types.json import Jsonb
    cur.execute("select to_regclass('tracker_private.edge_matches')")
    if cur.fetchone()[0] is None:
        return
    # Use PostgreSQL's transaction date, matching the generation timestamp.
    cur.execute("select (now() at time zone 'UTC')::date")
    today=cur.fetchone()[0]
    payload=edge_matches(snapshots,today)
    if payload is None or len(json.dumps(payload,ensure_ascii=False).encode())>EDGE_MATCHES_LIMIT:
        cur.execute("delete from tracker_private.edge_matches")
        return
    cur.execute("""insert into tracker_private.edge_matches(singleton,completed_at,utc_day,payload)
        values(true,now(),%s,%s) on conflict(singleton) do update set
        completed_at=excluded.completed_at,utc_day=excluded.utc_day,payload=excluded.payload""",
        (today,Jsonb(payload)))

def sync():
    started=time.monotonic()
    print("Checking PostgreSQL connectivity...",flush=True)
    diagnose_connection()
    with connect() as probe:
        with probe.cursor() as cur:
            cur.execute("select 1")
            cur.fetchone()
    print("PostgreSQL connection verified; reading Google Sheets...",flush=True)
    with connect() as conn:
        with conn.cursor() as cur:
            # Serialize collection as well as import against website edits.
            cur.execute("select pg_advisory_xact_lock(738412)")
            snapshots,jobs,apps=collect(sheet.connect())
            size=sum(len(json.dumps(v,ensure_ascii=False).encode()) for v in snapshots.values())+sum(len(json.dumps(v,ensure_ascii=False).encode()) for v in jobs.values())+sum(len(json.dumps(v,ensure_ascii=False).encode()) for v in apps.values())
            if size>LIMIT:raise ValueError("Shadow payload exceeds storage guard")
            print("Source collected; starting transactional import...",flush=True)
            cur.execute("select pg_database_size(current_database())")
            database_bytes=cur.fetchone()[0]
            if database_bytes>300*1024*1024:raise ValueError("Database storage guard")
            ensure_query_indexes(cur)
            changed,reused=write_incremental_snapshots(cur,snapshots)
            upsert_jobs(cur,((company,key,row) for (company,key),row in jobs.items()))
            upsert_applications(cur,apps.items())
            try:
                validate_snapshots(cur,snapshots)
            except ValueError:
                # A stored digest may be inconsistent with its payload. Repair
                # from the authoritative source, then validate again or roll back.
                print("Incremental validation mismatch; rewriting source snapshots",flush=True)
                write_snapshots(cur,snapshots)
                validate_snapshots(cur,snapshots)
                changed,reused=len(snapshots),0
            print(f"Snapshot payloads written: {changed}; reused: {reused}",flush=True)
            cur.execute("insert into tracker_private.sync_runs(sheet_count,job_count,application_count,payload_bytes) values(%s,%s,%s,%s)",(len(snapshots),len(jobs),len(apps),size))
            # Optional edge publication must not break the authoritative import.
            try:
                with conn.transaction():
                    publish_edge_matches(cur,snapshots)
            except Exception:
                print("Optional edge snapshot publication unavailable",flush=True)
            cur.execute("delete from tracker_private.sessions where expires_at<=now()")
            cur.execute("delete from tracker_private.sync_runs where completed_at<now()-interval '90 days'")
    write_sync_summary(sheets=len(snapshots),jobs=len(jobs),applications=len(apps),
                       payload_bytes=size,database_bytes=database_bytes,changed=changed,reused=reused,
                       elapsed=time.monotonic()-started)
    print(f"Validated snapshots: {len(snapshots)}; job keys: {len(jobs)}; application keys: {len(apps)}; payload bytes: {size}")

if __name__=="__main__":
    try:sync()
    except Exception as exc:
        # Never print connection strings or private row content.
        print("Shadow sync failed:",type(exc).__name__)
        if type(exc).__name__ in ("OperationalError","ProgrammingError","InterfaceError"):
            print(connection_hint(exc))
        raise SystemExit(1)

