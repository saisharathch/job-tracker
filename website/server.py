"""Private website API; only existing application manual fields are writable."""
import os
import hashlib
import secrets
import time
import logging
import math
from typing import Annotated
from datetime import date, datetime, timezone
from pathlib import Path
from threading import Lock
from collections import OrderedDict
from contextlib import contextmanager
from contextvars import ContextVar
from functools import wraps
from fastapi import FastAPI, Depends, HTTPException, Response, Request, Query
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.staticfiles import StaticFiles
from starlette.middleware.gzip import GZipMiddleware
from pydantic import BaseModel
from tracker import application_management as am
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from tracker import sheet, posting_freshness, eligibility
from tracker.skills import canonical, tokens
from website.sync_health import RecentTraffic, mirror_status
from website.salary import parse_salary, salary_overlaps
from tracker import snapshot_reads

_traffic = RecentTraffic()

app = FastAPI(title="Private Job Tracker", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=1024, compresslevel=3)
# A mutable accumulator is shared with FastAPI's synchronous worker thread,
# but is isolated to one request. Fixed names only, no credentials or row data.
_stages = ContextVar("api_stages", default=None)
_STAGE_NAMES = ("auth", "db", "sheets", "filter", "page")

@contextmanager
def timed_stage(name):
    stages = _stages.get()
    if stages is None:
        yield
        return
    started = time.perf_counter()
    try:
        yield
    finally:
        stages[name] = stages.get(name, 0) + (time.perf_counter()-started)*1000

def timed(name):
    def decorate(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            with timed_stage(name):
                return fn(*args, **kwargs)
        return wrapped
    return decorate

@app.middleware("http")
async def api_timing(request:Request,call_next):
    if not request.url.path.startswith("/api/"):
        return await call_next(request)
    started=time.perf_counter()
    stages={}
    token=_stages.set(stages)
    try:
        response=await call_next(request)
    except Exception:
        _traffic.record(getattr(request.scope.get("route"),"path","unknown"),500,
                        (time.perf_counter()-started)*1000)
        raise
    finally:
        _stages.reset(token)
    if request.url.path.startswith("/api/"):
        elapsed=(time.perf_counter()-started)*1000
        _traffic.record(getattr(request.scope.get("route"),"path","unknown"),
                        response.status_code,elapsed)
        # Detailed stages are useful for successful requests only. DB time
        # can include authentication, so stage durations are not additive.
        metrics=[f"app;dur={elapsed:.1f}"]
        if 200 <= response.status_code < 300:
            metrics.extend(f"{name};dur={stages[name]:.1f}" for name in _STAGE_NAMES if name in stages)
        response.headers["Server-Timing"]=", ".join(metrics)
        if elapsed>=1000:
            # Fixed route templates only; never log search terms or private data.
            route=getattr(request.scope.get("route"),"path","unknown")
            logging.getLogger("uvicorn.error").info("Slow API route=%s status=%s duration_ms=%.1f cache=%s",route,response.status_code,elapsed,response.headers.get("X-Tracker-Cache","none"))
    return response

bearer = HTTPBearer(auto_error=False)
VIEWS = {"insights":"Job Insights", "analytics":"Application Analytics", "matches":"Top Matches", "digest":"Daily Job Digest", "applications":"Application Tracker",
         "followups":"Application Follow-ups", "audit":"Discovery Audit", "unknown":"Unknown Posting Date"}
_cache = {}
_lock = Lock()
CACHE_SECONDS=60


def cached_result(key, refresh=False):
    if refresh or key in ("applications","saved"):
        return None
    entry=_cache.get(key)
    if not entry or time.monotonic()-entry[0]>=CACHE_SECONDS:
        return None
    # Date-sensitive results must not survive the UTC posting-date boundary.
    if key in ("jobs","matches","digest","insights") and entry[1]["updated_at"][:10]!=datetime.now(timezone.utc).date().isoformat():
        return None
    return entry

def google_user(credentials):
    audience = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    allowed = {x.strip().casefold() for x in os.getenv("ALLOWED_EMAILS","").split(",") if x.strip()}
    if not audience or not allowed:
        raise HTTPException(503, "Website authentication is not configured")
    if credentials is None:
        raise HTTPException(401, "Sign in required")
    try:
        claims = id_token.verify_oauth2_token(credentials.credentials, google_requests.Request(), audience)
    except Exception:
        raise HTTPException(401, "Invalid or expired sign-in")
    if claims.get("email_verified") is not True or claims.get("email","").casefold() not in allowed:
        raise HTTPException(403, "Account not authorized")
    return claims["email"]

COOKIE="__Host-jt_session"
SESSION_SECONDS=7*24*60*60
# Keep at most two idle connections; authorization is always checked in SQL.
_db_idle=[]
_db_guard=Lock()

@contextmanager
def db_connect(*, read_only=False, fresh=False):
    from database.migrate import connect
    with _db_guard:
        conn=_db_idle.pop() if _db_idle and not fresh else None
    if conn is not None:
        try:
            conn.autocommit=read_only
            if not read_only:
                # Never replay writes; check a reused connection before entering
                # a transaction that may also modify Google Sheets.
                conn.execute("select 1")
                conn.rollback()
        except Exception:
            conn.close()
            conn=None
    if conn is None:
        conn=connect()
    try:
        conn.autocommit=read_only
        yield conn
        if not read_only:
            conn.commit()
    except BaseException:
        conn.close()
        raise
    else:
        with _db_guard:
            if len(_db_idle)<2 and not conn.closed:
                _db_idle.append(conn)
            else:
                conn.close()

@timed("db")
def db_read(sql, params=None, *, many=False):
    """One autocommit SELECT, with one reconnect on a connection failure.

    Reads still query PostgreSQL every time (including session authorization).
    No transaction commit or health-check round trip is needed for this path.
    Only single SELECT statements belong here; writes use db_connect().
    """
    from psycopg import OperationalError, InterfaceError
    for attempt in range(2):
        try:
            with db_connect(read_only=True,fresh=attempt>0) as conn:
                cursor=conn.execute(sql,params)
                return cursor.fetchall() if many else cursor.fetchone()
        except (OperationalError,InterfaceError) as exc:
            state=getattr(exc,"sqlstate",None)
            if attempt or (state and not state.startswith("08")):
                raise

def session_failure(exc):
    # Fixed diagnostic labels only; never log raw exceptions or credentials.
    import logging
    from database.migrate import connection_hint
    if not os.getenv("DATABASE_URL"):
        reason="DATABASE_URL is missing from Render"
    elif getattr(exc,"sqlstate",None)=="42P01":
        reason="Session table is missing"
    elif getattr(exc,"sqlstate",None)=="42501":
        reason="Database permission denied"
    elif isinstance(exc,ValueError):
        reason="Database connection configuration invalid"
    else:
        reason=connection_hint(exc)
    logging.getLogger("uvicorn.error").error("Session database failure: %s (%s)",reason,type(exc).__name__)
    return HTTPException(503,"Session service temporarily unavailable")

def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()

def same_origin(request):
    # All browser writes require an explicit same-origin request.
    origin=request.headers.get("origin","")
    expected=os.getenv("WEBSITE_ORIGIN","https://private-job-tracker.onrender.com")
    allowed_origins={expected, "https://private-job-tracker.onrender.com"}
    if origin not in allowed_origins:
        raise HTTPException(403,"Cross-origin request rejected")

@timed("auth")
def authorized(request:Request, credentials: HTTPAuthorizationCredentials = Depends(bearer)):
    if credentials is not None:
        return google_user(credentials)
    token=request.cookies.get(COOKIE,"")
    if not token or len(token)>128:
        raise HTTPException(401,"Sign in required")
    if request.method not in ("GET","HEAD","OPTIONS"):
        same_origin(request)
    try:
        row=db_read("select email from tracker_private.sessions where token_hash=%s and expires_at>now()",(token_hash(token),))
    except Exception as exc:
        raise session_failure(exc) from None
    if not row:raise HTTPException(401,"Session expired")
    allowed={x.strip().casefold() for x in os.getenv("ALLOWED_EMAILS","").split(",") if x.strip()}
    if not os.getenv("GOOGLE_CLIENT_ID") or row[0].casefold() not in allowed:
        raise HTTPException(403,"Account not authorized")
    return row[0]

class LoginBody(BaseModel):
    credential:str

@app.post("/api/session")
def login_session(body:LoginBody,request:Request,response:Response):
    same_origin(request)
    email=google_user(HTTPAuthorizationCredentials(scheme="Bearer",credentials=body.credential))
    token=secrets.token_urlsafe(32)
    try:
        with db_connect() as conn:
            previous=request.cookies.get(COOKIE,"")
            if previous and len(previous)<=128:
                conn.execute("delete from tracker_private.sessions where token_hash=%s",(token_hash(previous),))
            conn.execute("insert into tracker_private.sessions(token_hash,email,expires_at) values(%s,%s,now()+interval '7 days')",(token_hash(token),email))
    except Exception as exc:
        raise session_failure(exc) from None
    response.set_cookie(COOKIE,token,max_age=SESSION_SECONDS,secure=True,httponly=True,samesite="strict",path="/")
    response.headers["Cache-Control"]="private, no-store"
    return {"email":email}

@app.get("/api/session")
def current_session(response:Response,user=Depends(authorized)):
    response.headers["Cache-Control"]="private, no-store"
    return {"email":user}

@app.delete("/api/session")
def logout_session(request:Request,response:Response):
    same_origin(request)
    token=request.cookies.get(COOKIE,"")
    if token and len(token)<=128:
        try:
            with db_connect() as conn:
                conn.execute("delete from tracker_private.sessions where token_hash=%s",(token_hash(token),))
        except Exception:
            raise HTTPException(503,"Logout unavailable; retry")
    response.delete_cookie(COOKIE,path="/",secure=True,httponly=True,samesite="strict")
    response.headers["Cache-Control"]="private, no-store"
    return {"signed_out":True}

_mirror_disabled_until=0.0

@contextmanager
def synchronized_write():
    """Serialize website writes against the scheduled mirror import."""
    if not os.getenv("DATABASE_URL"):
        yield None
        return
    with db_connect() as conn:
        conn.execute("select pg_advisory_xact_lock(738412)")
        yield conn

def invalidate_mirror(conn):
    # Retain all data but expire snapshots durably before changing Sheets.
    # Commit the invalidation using a separate connection while holding the lock.
    global _mirror_disabled_until
    _cache.clear()
    _mirror_disabled_until=time.monotonic()+8*3600
    if conn is not None:
        with db_connect() as marker:
            marker.execute("update tracker_private.snapshots set imported_at='epoch'")
        # Durable invalidation is sufficient; a complete new import can resume mirror reads immediately.
        _mirror_disabled_until=0.0

def refresh_edited_snapshot(conn,name,values):
    if conn is None:return
    from database.migrate import digest, upsert_jobs, upsert_applications
    from psycopg.types.json import Jsonb
    headers,rows=values[0],values[1:]
    conn.execute("""insert into tracker_private.snapshots(sheet_name,headers,rows,row_count,digest)
        values(%s,%s,%s,%s,%s) on conflict(sheet_name) do update set
        headers=excluded.headers,rows=excluded.rows,row_count=excluded.row_count,
        digest=excluded.digest,imported_at=now()""",
        (name,Jsonb(headers),Jsonb(rows),len(rows),digest([headers,rows])))
    if headers==sheet.COMPANY_JOB_HEADERS or (name=="Application Tracker" and headers==am.HEADERS):
        records=[dict(zip(headers,raw)) for raw in rows]
        with conn.cursor() as cur:
            # Keep sequential duplicate handling, and avoid rewriting unchanged payloads.
            if headers==sheet.COMPANY_JOB_HEADERS:
                upsert_jobs(cur,((name,r["job_key"],r) for r in records if r.get("job_key")))
            else:
                upsert_applications(cur,((r["job_key"],r) for r in records if r.get("job_key")))


def snapshot_values(name):
    # Optional shadow reads, only for non-mutable reports; stale or unavailable
    # snapshots fall back to the authoritative spreadsheet.
    if not os.getenv("DATABASE_URL") or time.monotonic()<_mirror_disabled_until:return None
    try:
        row=db_read("select headers,rows from tracker_private.snapshots where sheet_name=%s and imported_at>now()-interval '8 hours' and imported_at=(select completed_at from tracker_private.sync_runs order by id desc limit 1)",(name,))
        return [row[0],*row[1]] if row else None
    except Exception:
        return None

@app.get("/api/sync-status")
def sync_status(response:Response,user=Depends(authorized)):
    response.headers["Cache-Control"]="private, no-store"
    configured=bool(os.getenv("DATABASE_URL"))
    if not configured:
        result=mirror_status(None,configured=False)
    else:
        try:
            # One indexed query piggybacks on the existing status refresh;
            # a recent run alone does not prove the generation is readable.
            row=db_read("""select r.completed_at,r.sheet_count,r.job_count,r.application_count,
                    (select count(*) from tracker_private.snapshots s where s.imported_at=r.completed_at)
                    from tracker_private.sync_runs r order by r.id desc limit 1""")
            result=mirror_status(row,configured=True,paused=time.monotonic()<_mirror_disabled_until)
        except Exception:
            result=mirror_status(None,configured=True)
            result["mirror_status"]="unavailable"
    return {**result,"recent_api":_traffic.snapshot()}

@app.get("/api/config")
def config():
    return {"google_client_id":os.getenv("GOOGLE_CLIENT_ID","")}

@app.get("/api/health")
def health():
    return {"status":"ok"}

@app.get("/api/views/{view}")
def get_view(view: str, response: Response, user=Depends(authorized), refresh:bool=False):
    if view not in VIEWS:
        raise HTTPException(404,"Unknown view")
    response.headers["Cache-Control"]="private, no-store"
    # Immutable report cache hits need not wait for unrelated Sheets I/O.
    cached=cached_result(view,refresh)
    if cached:
        response.headers["X-Tracker-Cache"]="hit"
        return cached[1]
    with _lock:
        cached=cached_result(view,refresh)
        if cached:
            response.headers["X-Tracker-Cache"]="hit"
            return cached[1]
        response.headers["X-Tracker-Cache"]="bypass" if refresh or view=="applications" else "miss"
        try:
            import gspread
            values=snapshot_values(VIEWS[view]) if view in ("audit","insights","analytics","unknown","matches") else None
            source="postgresql" if values is not None else "sheets"
            if view=="matches" and values is not None:
                canonical=mirror_company_rows()
                if canonical is None:
                    values=None
                    source="sheets"
                else:
                    values=snapshot_reads.match_values(values,canonical,datetime.now(timezone.utc).date())
                    if values is None:source="sheets"
            if values is None:
                with timed_stage("sheets"):
                    values=sheet.connect().worksheet(VIEWS[view]).get_all_values()
        except gspread.WorksheetNotFound:
            raise HTTPException(404,"Worksheet not available yet")
        except Exception:
            raise HTTPException(503,"Tracker data temporarily unavailable")
        headers=values[0] if values else []
        rows=[dict(zip(headers,r)) for r in values[1:] if any(r)]
        if view=="applications":
            if headers!=am.HEADERS:raise HTTPException(503,"Application register schema mismatch")
            for row in rows:
                row["tracking_status"]=next((v for v in TRACKED if v.casefold()==row.get("tracking_status","").strip().casefold()),row.get("tracking_status","").strip())
        if view in ("matches","digest","insights") and "posted_date" in headers:
            today=datetime.now(timezone.utc).date()
            rows=[r for r in rows if posting_freshness.recent(r.get("posted_date"),today) and (r.get("verification_status") or r.get("status") or "").strip().casefold() not in {"closed","excluded"}]
        result={"columns":headers,"rows":rows,"updated_at":datetime.now(timezone.utc).isoformat(),"source":source}
        if view!="applications":
            _cache[view]=(time.monotonic(),result)
        return result

class ApplicationPatch(BaseModel):
    job_key: str
    fields: dict[str,str]
    expected_fields: dict[str,str] | None = None

MANUAL_FIELDS=set(am.HEADERS[7:12])

def validate_patch(fields):
    if not fields or not set(fields)<=MANUAL_FIELDS:
        raise HTTPException(422,"Only application dates, stage and notes may be edited")
    for name,value in fields.items():
        if name.endswith("_date") and value and (not am.iso(value) or am.iso(value).isoformat()!=value):
            raise HTTPException(422,"Dates must use YYYY-MM-DD")
        if name=="interview_stage" and value and value not in am.STAGES:
            raise HTTPException(422,"Unknown interview stage")
        if len(value)>10000:
            raise HTTPException(422,"Field too long")

@app.patch("/api/applications")
def update_application(body: ApplicationPatch,user=Depends(authorized)):
    global _mirror_disabled_until
    validate_patch(body.fields)
    if body.expected_fields is not None and set(body.expected_fields)!=set(body.fields):
        raise HTTPException(422,"Expected fields must match the edited fields")
    with _lock:
        try:
            with synchronized_write() as conn:
                ws=sheet.connect().worksheet("Application Tracker")
                values=ws.get_all_values()
                if not values or values[0]!=am.HEADERS:
                    raise HTTPException(409,"Application Tracker schema mismatch")
                rows=[n for n,r in enumerate(values[1:],2) if r and r[0]==body.job_key]
                if not body.job_key or len(rows)!=1:
                    raise HTTPException(409,"Application not uniquely identified")
                if body.expected_fields is not None:
                    current=dict(zip(am.HEADERS,values[rows[0]-1]))
                    if any(current.get(k,"")!=v for k,v in body.expected_fields.items()):
                        raise HTTPException(409,"Application changed since you opened it. Cancel, reload and review before editing again.")
                from gspread.utils import rowcol_to_a1
                patches=[{"range":rowcol_to_a1(rows[0],am.HEADERS.index(k)+1),"values":[[v]]} for k,v in body.fields.items()]
                invalidate_mirror(conn)
                ws.batch_update(patches,value_input_option="RAW")
                try:
                    refresh_edited_snapshot(conn,"Application Tracker",ws.get_all_values())
                except Exception:
                    if conn is not None:conn.rollback()
                    return {"saved":True,"mirror_pending":True}
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503,"Application update unavailable")
    return {"saved":True}

# Company rows remain the canonical status source. Saved = Interested.
STATUS_VALUES={"Interested","New","Applied","Interview","Offer","Rejected","Accepted","Withdrawn"}
TRACKED={"Applied","Interview","Offer","Rejected","Accepted","Withdrawn"}

def allowed_transition(old,new):
    old=(old or "New").strip().casefold()
    if old in ("new","interested"):
        return new in ("New","Interested","Applied")
    if old in ("applied","interview","offer","rejected","accepted","withdrawn"):
        return new in TRACKED
    return False

def company_rows(sh,include_disabled=False):
    companies=sheet.read_companies(sh.worksheet("Companies"))
    names=list(dict.fromkeys(c["company"] for c in companies if include_disabled or c["enabled"]))
    tabs={w.title:w for w in sh.worksheets()}
    result=[]
    # Batch values reads rather than one request for each company.
    names=[n for n in names if n in tabs]
    if not names:return result
    from gspread.utils import rowcol_to_a1
    last=rowcol_to_a1(1,len(sheet.COMPANY_JOB_HEADERS))[:-1]
    ranges=["'"+n.replace("'","''")+"'!A:"+last for n in names]
    for offset in range(0,len(names),20):
        chunk=names[offset:offset+20]
        payload=sh.values_batch_get(ranges[offset:offset+20])
        entries=payload.get("valueRanges",[])
        if len(entries)!=len(chunk):raise ValueError("Incomplete company batch")
        for name,entry in zip(chunk,entries):
            vals=entry.get("values",[])
            if not vals or vals[0]!=sheet.COMPANY_JOB_HEADERS:
                vals=tabs[name].get_all_values()
            if not vals or vals[0]!=sheet.COMPANY_JOB_HEADERS:
                raise ValueError("Company schema mismatch")
            result.extend((name,n,dict(zip(vals[0],row))) for n,row in enumerate(vals[1:],2) if row)
    return result

def mirror_company_rows():
    """Read a complete recent snapshot, otherwise fall back to Sheets."""
    if not os.getenv("DATABASE_URL") or time.monotonic()<_mirror_disabled_until:
        return None
    try:
        import json
        records=db_read("""with latest as (select completed_at,sheet_count from tracker_private.sync_runs order by id desc limit 1)
                select sheet_name,headers,rows from tracker_private.snapshots,latest
                where imported_at=latest.completed_at and imported_at>now()-interval '8 hours'
                and latest.sheet_count=(select count(*) from tracker_private.snapshots s where s.imported_at=latest.completed_at)
                and (sheet_name='Companies' or headers=%s::jsonb)""",
                (json.dumps(sheet.COMPANY_JOB_HEADERS),),many=True)
        return snapshot_reads.canonical_rows({name:(headers,rows) for name,headers,rows in records})
    except Exception:
        return None

@timed("filter")
def browse_rows(rows,today,saved=False):
    return snapshot_reads.browse_rows(rows,today,saved)

def status_of(row):
    return row.get("tracking_status") or row.get("verification_status") or row.get("collection_status") or row.get("status") or ""


def job_score(row):
    try:
        return float(row.get("match_score") or row.get("resume_skill_match_pct") or 0)
    except (ValueError,TypeError):
        return 0


def resume_score(row):
    """Stored resume evidence is distinct from keyword match_score (not a probability)."""
    try:
        value=float(row.get("resume_skill_match_pct",""))
        return value if math.isfinite(value) and 0<=value<=100 else None
    except (ValueError,TypeError):
        return None


def age_of(row,today):
    try:
        return (today-date.fromisoformat(row.get("posted_date",""))).days
    except (ValueError,TypeError):
        return None


def salary_stated(row):
    value=str(row.get("salary") or "").strip().casefold()
    return bool(value and value not in {"unknown","not specified","not provided","n/a","none","-","undisclosed","not available","not disclosed","not listed","salary not provided"})


def employment_evidence(row):
    # Only explicit evidence: do not infer full-time from a typical job title.
    value=str(row.get("employment_type") or "").strip().casefold()
    # Existing schemas do not collect employment type separately. Only an
    # explicit parenthetical/suffix marker or clear internship title qualifies.
    if not value:
        title=str(row.get("title") or "").casefold()
        import re
        match=re.search(r"(?:\(|\[|\s[-–—]\s)(full[ -]time|part[ -]time|contract|contractor|temporary|internship|intern)(?:[)\]]|$)",title)
        value=match.group(1) if match else ("intern" if re.search(r"\b(?:intern|internship)$",title.strip()) else "")
    import re
    for label,pattern in (("internship",r"\b(?:internship|intern)\b"),("part-time",r"\bpart[ -]time\b"),("full-time",r"\bfull[ -]time\b"),("contract",r"\b(?:contractor|contract|temporary)\b")):
        if re.search(pattern,value):return label
    return "unknown"


class JobPageIndex:
    """One immutable browse result, with bounded reuse of filter/sort work."""
    QUERY_LIMIT=8

    def __init__(self,result):
        self.result=result
        rows=result["rows"]
        self.index=[(r,status_of(r)) for r in rows]
        self.search_text=None
        today=datetime.now(timezone.utc).date()
        self.skills=[{canonical(t) for t in tokens(r.get("tech_stack","")) if not t.endswith("*")} for r in rows]
        self.resume=[resume_score(r) for r in rows]
        self.ages=[age_of(r,today) for r in rows]
        self.salaries=[parse_salary(r.get("salary")) for r in rows]
        self.facets={"companies":sorted({r["company"] for r in rows if r.get("company")}),
                     "locations":sorted({r["location"] for r in rows if r.get("location")}),
                     "statuses":sorted({status for _,status in self.index if status}),
                     "roles":sorted({r["role_type"] for r in rows if r.get("role_type")}),
                     "sponsorships":sorted({r["sponsorship"] for r in rows if r.get("sponsorship")}),
                     "skills":sorted(set().union(*self.skills)) if self.skills else [],
                     "salary_periods":{period:sum(p is not None and p[2]==period for p in self.salaries)
                                       for period in ("annual","hourly","unspecified")}}
        self.queries=OrderedDict()
        self.guard=Lock()

    def page(self,limit,offset,q,company,location,status,sort,*,role="",skill="",sponsorship="",remote_only=False,max_age_days=0,min_match=0,salary_only=False,employment="",salary_period="",salary_min=None,salary_max=None):
        # Match all words regardless of their order; quoted/regex search is not required.
        terms=tuple(sorted(set(q.casefold().split())))
        skill=canonical(skill)
        key=(terms,company,location,status,sort,role,skill,sponsorship,remote_only,max_age_days,min_match,salary_only,employment,salary_period,salary_min,salary_max)
        # Lock only this generation's CPU work; no network I/O under this lock.
        with self.guard:
            rows=self.queries.get(key)
            if rows is None:
                if terms and self.search_text is None:
                    self.search_text=[" ".join(str(v) for v in r.values()).casefold() for r,_ in self.index]
                rows=[r for n,(r,rs) in enumerate(self.index) if
                      (not company or r.get("company")==company) and
                      (not location or r.get("location")==location) and
                      (not status or rs==status) and
                      (not role or r.get("role_type")==role) and
                      (not skill or skill in self.skills[n]) and
                      (not sponsorship or r.get("sponsorship")==sponsorship) and
                      (not remote_only or str(r.get("remote","")).strip().casefold()=="yes") and
                      (not max_age_days or (self.ages[n] is not None and 0<=self.ages[n]<max_age_days)) and
                      (not min_match or (self.resume[n] is not None and self.resume[n]>=min_match)) and
                      (not salary_only or salary_stated(r)) and
                      salary_overlaps(self.salaries[n],salary_period,salary_min,salary_max) and
                      (not employment or employment_evidence(r)==employment) and
                      (not terms or all(term in self.search_text[n] for term in terms))]
                if sort=="recent":rows.sort(key=lambda r:r.get("posted_date") or "",reverse=True)
                elif sort=="score":rows.sort(key=job_score,reverse=True)
                elif sort=="company":rows.sort(key=lambda r:(r.get("company") or "").casefold())
                elif sort=="recommended":
                    # Stable ordering: highest known resume fit, newest posting, then original order.
                    rows.sort(key=lambda r:r.get("posted_date") or "",reverse=True)
                    def recommended(r):
                        value=resume_score(r)
                        return value if value is not None else -1
                    rows.sort(key=recommended,reverse=True)
                self.queries[key]=rows
                if len(self.queries)>self.QUERY_LIMIT:
                    self.queries.popitem(last=False)
            else:
                self.queries.move_to_end(key)
        return {**self.result,"rows":rows[offset:offset+limit],"total":len(rows),
                "offset":offset,"limit":limit,"record_count":len(self.index),"facets":self.facets}


@timed("page")
def job_page(result,limit,offset,q,company,location,status="",sort="default",index=None,**filters):
    if limit is None:return result
    return (index if index is not None else JobPageIndex(result)).page(limit,offset,q,company,location,status,sort,**filters)

@app.get("/api/jobs")
def jobs(response:Response,saved:bool=False,user=Depends(authorized),
         limit:int|None=Query(None,ge=1,le=200),offset:int=Query(0,ge=0),
         q:str=Query("",max_length=500),company:str=Query("",max_length=500),
         location:str=Query("",max_length=500),status:str=Query("",max_length=500),
         sort:str=Query("default",pattern="^(default|recent|score|company|recommended)$"),refresh:bool=False,
         role:Annotated[str,Query(max_length=100)]="",skill:Annotated[str,Query(max_length=100)]="",
         sponsorship:Annotated[str,Query(max_length=100)]="",remote_only:bool=False,
         max_age_days:Annotated[int,Query(ge=0,le=30)]=0,min_match:Annotated[int,Query(ge=0,le=100)]=0,
         salary_only:bool=False,employment:Annotated[str,Query(pattern="^(|full-time|part-time|contract|internship|unknown)$")]="",
         salary_period:Annotated[str,Query(pattern="^(|annual|hourly|unspecified)$")]="",
         salary_min:Annotated[int|None,Query(ge=1,le=10000000)]=None,
         salary_max:Annotated[int|None,Query(ge=1,le=10000000)]=None):
    if bool(salary_period)!=(salary_min is not None or salary_max is not None):
        raise HTTPException(422,"Choose a salary period and at least one amount")
    if salary_min is not None and salary_max is not None and salary_min>salary_max:
        raise HTTPException(422,"Minimum salary cannot exceed maximum salary")
    filters=dict(role=role,skill=skill,sponsorship=sponsorship,remote_only=remote_only,max_age_days=max_age_days,min_match=min_match,salary_only=salary_only,employment=employment,salary_period=salary_period,salary_min=salary_min,salary_max=salary_max)
    if limit is None and (any(filters.values()) or sort=="recommended"):
        limit=20  # advanced requests are always bounded, even without an explicit limit
    response.headers["Cache-Control"]="private, no-store"
    cachekey="saved" if saved else "jobs"
    cached=cached_result(cachekey,refresh)
    if cached:
        response.headers["X-Tracker-Cache"]="hit"
        return job_page(cached[1],limit,offset,q,company,location,status,sort,cached[2],**filters)
    with _lock:
        cached=cached_result(cachekey,refresh)
        if cached:
            response.headers["X-Tracker-Cache"]="hit"
            return job_page(cached[1],limit,offset,q,company,location,status,sort,cached[2],**filters)
        response.headers["X-Tracker-Cache"]="bypass" if refresh or saved else "miss"
        try:
            raw=None if saved else mirror_company_rows()
            source="postgresql" if raw is not None else "sheets"
            if raw is None:
                with timed_stage("sheets"):
                    raw=company_rows(sheet.connect(),include_disabled=saved)
            rows=browse_rows(raw,datetime.now(timezone.utc).date(),saved)
        except Exception:
            raise HTTPException(503,"Job data temporarily unavailable")
        result={"columns":sheet.COMPANY_JOB_HEADERS,"rows":rows,"updated_at":datetime.now(timezone.utc).isoformat(),"source":source}
        index=JobPageIndex(result) if not saved or limit is not None else None
        if not saved:
            _cache[cachekey]=(time.monotonic(),result,index)
    return job_page(result,limit,offset,q,company,location,status,sort,index,**filters)

class StatusPatch(BaseModel):
    company:str
    job_key:str
    expected_status:str
    tracking_status:str

@app.patch("/api/jobs/status")
def update_status(body:StatusPatch,user=Depends(authorized)):
    global _mirror_disabled_until
    if body.tracking_status not in STATUS_VALUES or not allowed_transition(body.expected_status,body.tracking_status):
        raise HTTPException(422,"Invalid status transition; application history cannot be reset")
    with _lock:
        try:
            with synchronized_write() as conn:
                sh=sheet.connect()
                names={c["company"] for c in sheet.read_companies(sh.worksheet("Companies")) if c["enabled"]}
                if body.company not in names:raise HTTPException(404,"Company not found")
                ws=sh.worksheet(body.company)
                vals=ws.get_all_values()
                if not vals or vals[0]!=sheet.COMPANY_JOB_HEADERS:raise HTTPException(409,"Company schema mismatch")
                rows=[(n,dict(zip(vals[0],r))) for n,r in enumerate(vals[1:],2) if r]
                matches=[(n,r) for n,r in rows if r.get("job_key")==body.job_key]
                # The register may retain an older exact URL alias; resolve only within the same company.
                register=sh.worksheet("Application Tracker")
                av=register.get_all_values()
                if not av or av[0]!=am.HEADERS:raise HTTPException(409,"Application register schema mismatch")
                existing=[(n,dict(zip(av[0],r))) for n,r in enumerate(av[1:],2) if r]
                if not matches:
                    aliases=[r for _,r in existing if r.get("job_key")==body.job_key and r.get("company")==body.company]
                    if len(aliases)==1 and am.url_identity(aliases[0].get("job_url")):
                        matches=[(n,r) for n,r in rows if am.url_identity(r.get("job_url"))==am.url_identity(aliases[0]["job_url"])]
                if not body.job_key or len(matches)!=1:raise HTTPException(409,"Job not uniquely identified")
                n,row=matches[0]
                old=row.get("tracking_status","")
                if (old or "New").casefold()!=(body.expected_status or "New").casefold():
                    raise HTTPException(409,"Status changed; reload before editing")
                if not allowed_transition(old,body.tracking_status):raise HTTPException(422,"Invalid status transition")
                if not sheet.is_applied(row) and body.tracking_status!="New":
                    if not posting_freshness.available(row,datetime.now(timezone.utc).date()) or eligibility.stored_reason(row) or row.get("sponsorship")=="Not available":
                        raise HTTPException(409,"Job is no longer eligible")
                alias=am.url_identity(row.get("job_url"))
                reg=[(i,r) for i,r in existing if r.get("company")==body.company and (r.get("job_key")==row["job_key"] or (alias and am.url_identity(r.get("job_url"))==alias))]
                if len(reg)>1:raise HTTPException(409,"Duplicate application records; review in Sheets")
                if reg and body.tracking_status not in TRACKED:
                    raise HTTPException(409,"Existing application history cannot be reset")
                from gspread.utils import rowcol_to_a1
                col=sheet.COMPANY_JOB_HEADERS.index("tracking_status")+1
                def cell(tab,range_,value):
                    return {"range":"'"+tab.replace("'","''")+"'!"+range_,"values":[[value]]}
                patches=[cell(body.company,rowcol_to_a1(n,col),body.tracking_status)]
                if reg:
                    patches.append(cell("Application Tracker",f"E{reg[0][0]}",body.tracking_status))
                created=not reg and body.tracking_status in TRACKED
                if created:
                    new=am.merge([], [{**row,"tracking_status":body.tracking_status}],datetime.now(timezone.utc).date())[0]
                    target=len(av)+1
                    if target>register.row_count:register.add_rows(100)
                    patches.append({"range":f"'Application Tracker'!A{target}:O{target}","values":[[new.get(k,"") for k in am.HEADERS]]})
                invalidate_mirror(conn)
                sh.values_batch_update({"valueInputOption":"RAW","data":patches})
                try:
                    refresh_edited_snapshot(conn,body.company,ws.get_all_values())
                    if reg or created:refresh_edited_snapshot(conn,"Application Tracker",register.get_all_values())
                except Exception:
                    if conn is not None:conn.rollback()
                    return {"saved":True,"tracking_status":body.tracking_status,"register_pending":False,"mirror_pending":True}
        except HTTPException:raise
        except Exception:raise HTTPException(503,"Status update unavailable; reload before retrying")
    return {"saved":True,"tracking_status":body.tracking_status,"register_pending":False}

dist=Path(__file__).resolve().parent / "frontend" / "dist"
class FrontendFiles(StaticFiles):
    async def get_response(self,path,scope):
        response=await super().get_response(path,scope)
        # Vite fingerprints build assets; HTML must revalidate on deployments.
        if response.status_code in (200,304):
            if path.startswith("assets/"):
                response.headers["Cache-Control"]="public, max-age=31536000, immutable"
            else:
                response.headers["Cache-Control"]="no-cache"
        return response

if dist.is_dir():
    app.mount("/",FrontendFiles(directory=dist,html=True),name="frontend")

