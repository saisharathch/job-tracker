"""Optional PostgreSQL shadow import. Never writes to Google Sheets."""
import hashlib
import json
import os
from tracker import sheet, application_management as am

LIMIT=200*1024*1024

def connect():
    import psycopg
    from urllib.parse import urlsplit, parse_qs
    url=os.environ["DATABASE_URL"]
    mode=parse_qs(urlsplit(url).query).get("sslmode",["require"])[0]
    if mode not in ("require","verify-ca","verify-full"):
        raise ValueError("TLS required")
    return psycopg.connect(url,sslmode=mode,connect_timeout=15)

def digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def collect(sh):
    snapshots={};jobs={};apps={}
    for ws in sh.worksheets():
        vals=ws.get_all_values()
        if not vals:continue
        headers,rows=vals[0],vals[1:]
        if ws.title=="Application Tracker":
            if headers!=am.HEADERS:raise ValueError("Application schema mismatch")
            for raw in rows:
                if not any(raw):continue
                row=dict(zip(headers,raw));key=row.get("job_key")
                if not key or key in apps:raise ValueError("Missing or duplicate application key")
                apps[key]=row
        if headers==sheet.COMPANY_JOB_HEADERS:
            for raw in rows:
                if not any(raw):continue
                row=dict(zip(headers,raw));key=(ws.title,row.get("job_key"))
                if not key[1] or key in jobs:raise ValueError("Missing or duplicate company job key")
                jobs[key]=row
        snapshots[ws.title]=(headers,rows)
    if "Application Tracker" not in snapshots or not jobs:raise ValueError("Incomplete source")
    return snapshots,jobs,apps

def sync():
    from psycopg.types.json import Jsonb
    snapshots,jobs,apps=collect(sheet.connect())
    size=sum(len(json.dumps(v,ensure_ascii=False).encode()) for v in snapshots.values())+sum(len(json.dumps(v,ensure_ascii=False).encode()) for v in jobs.values())+sum(len(json.dumps(v,ensure_ascii=False).encode()) for v in apps.values())
    if size>LIMIT:raise ValueError("Shadow payload exceeds storage guard")
    with connect() as conn:
        with conn.cursor() as cur:
            cur.execute("select pg_advisory_xact_lock(738412)")
            cur.execute("select pg_database_size(current_database())")
            if cur.fetchone()[0]>300*1024*1024:raise ValueError("Database storage guard")
            for name,(headers,rows) in snapshots.items():
                cur.execute("""insert into tracker_private.snapshots(sheet_name,headers,rows,row_count,digest) values(%s,%s,%s,%s,%s)
                on conflict(sheet_name) do update set headers=excluded.headers,rows=excluded.rows,row_count=excluded.row_count,digest=excluded.digest,imported_at=now() where snapshots.digest<>excluded.digest""",(name,Jsonb(headers),Jsonb(rows),len(rows),digest([headers,rows])))
            for (company,key),row in jobs.items():
                cur.execute("""insert into tracker_private.jobs(company,job_key,payload) values(%s,%s,%s)
                on conflict(company,job_key) do update set payload=excluded.payload,imported_at=now() where jobs.payload<>excluded.payload""",(company,key,Jsonb(row)))
            for key,row in apps.items():
                cur.execute("""insert into tracker_private.applications(job_key,payload) values(%s,%s)
                on conflict(job_key) do update set payload=excluded.payload,imported_at=now() where applications.payload<>excluded.payload""",(key,Jsonb(row)))
            for name,(headers,rows) in snapshots.items():
                cur.execute("select headers,rows,row_count,digest from tracker_private.snapshots where sheet_name=%s",(name,))
                h,r,n,d=cur.fetchone()
                if n!=len(rows) or d!=digest([h,r]) or d!=digest([headers,rows]):raise ValueError("Snapshot validation failed")
            cur.execute("insert into tracker_private.sync_runs(sheet_count,job_count,application_count,payload_bytes) values(%s,%s,%s,%s)",(len(snapshots),len(jobs),len(apps),size))
            cur.execute("delete from tracker_private.sessions where expires_at<=now()")
            cur.execute("delete from tracker_private.sync_runs where completed_at<now()-interval '90 days'")
    print(f"Validated snapshots: {len(snapshots)}; job keys: {len(jobs)}; application keys: {len(apps)}; payload bytes: {size}")

if __name__=="__main__":
    try:sync()
    except Exception as exc:
        # Never print connection strings or private row content.
        print("Shadow sync failed:",type(exc).__name__)
        raise SystemExit(1)
