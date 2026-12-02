"""Private website API; only existing application manual fields are writable."""
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from fastapi import FastAPI, Depends, HTTPException, Response
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from tracker import application_management as am
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token
from tracker import sheet, posting_freshness, eligibility

app = FastAPI(title="Private Job Tracker", docs_url=None, redoc_url=None, openapi_url=None)
bearer = HTTPBearer(auto_error=False)
VIEWS = {"insights":"Job Insights", "analytics":"Application Analytics", "matches":"Top Matches", "digest":"Daily Job Digest", "applications":"Application Tracker",
         "followups":"Application Follow-ups", "audit":"Discovery Audit", "unknown":"Unknown Posting Date"}
_cache = {}
_lock = Lock()

def authorized(credentials: HTTPAuthorizationCredentials = Depends(bearer)):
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

@app.get("/api/config")
def config():
    return {"google_client_id":os.getenv("GOOGLE_CLIENT_ID","")}

@app.get("/api/health")
def health():
    return {"status":"ok"}

@app.get("/api/views/{view}")
def get_view(view: str, response: Response, user=Depends(authorized)):
    if view not in VIEWS:
        raise HTTPException(404,"Unknown view")
    response.headers["Cache-Control"]="private, no-store"
    with _lock:
        cached=_cache.get(view)
        if cached and time.monotonic()-cached[0]<300:
            return cached[1]
        try:
            import gspread
            values=sheet.connect().worksheet(VIEWS[view]).get_all_values()
        except gspread.WorksheetNotFound:
            raise HTTPException(404,"Worksheet not available yet")
        except Exception:
            raise HTTPException(503,"Tracker data temporarily unavailable")
        headers=values[0] if values else []
        rows=[dict(zip(headers,r)) for r in values[1:] if any(r)]
        if view in ("matches","digest") and "posted_date" in headers:
            today=datetime.now(timezone.utc).date()
            rows=[r for r in rows if posting_freshness.recent(r.get("posted_date"),today)]
        result={"columns":headers,"rows":rows,"updated_at":datetime.now(timezone.utc).isoformat()}
        _cache[view]=(time.monotonic(),result)
        return result

class ApplicationPatch(BaseModel):
    job_key: str
    fields: dict[str,str]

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
    validate_patch(body.fields)
    with _lock:
        try:
            ws=sheet.connect().worksheet("Application Tracker")
            values=ws.get_all_values()
            if not values or values[0]!=am.HEADERS:
                raise HTTPException(409,"Application Tracker schema mismatch")
            rows=[n for n,r in enumerate(values[1:],2) if r and r[0]==body.job_key]
            if not body.job_key or len(rows)!=1:
                raise HTTPException(409,"Application not uniquely identified")
            from gspread.utils import rowcol_to_a1
            patches=[{"range":rowcol_to_a1(rows[0],am.HEADERS.index(k)+1),"values":[[v]]} for k,v in body.fields.items()]
            ws.batch_update(patches,value_input_option="RAW")
            _cache.pop("applications",None)
            _cache.pop("followups",None)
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

def company_rows(sh):
    companies=sheet.read_companies(sh.worksheet("Companies"))
    names=list(dict.fromkeys(c["company"] for c in companies if c["enabled"]))
    tabs={w.title:w for w in sh.worksheets()}
    result=[]
    # Batch values reads rather than one request for each company.
    names=[n for n in names if n in tabs]
    if not names:return result
    ranges=["'"+n.replace("'","''")+"'!A:Z" for n in names]
    for offset in range(0,len(names),20):
        chunk=names[offset:offset+20]
        payload=sh.values_batch_get(ranges[offset:offset+20])
        for name,entry in zip(chunk,payload.get("valueRanges",[])):
            vals=entry.get("values",[])
            if not vals or vals[0]!=sheet.COMPANY_JOB_HEADERS:
                continue
            result.extend((name,n,dict(zip(vals[0],row))) for n,row in enumerate(vals[1:],2) if row)
    return result

def browse_rows(rows,today,saved=False):
    output=[]; seen=set()
    for _,_,row in rows:
        key=row.get("job_key")
        if not key or key in seen or eligibility.stored_reason(row) or row.get("sponsorship")=="Not available":continue
        if saved:
            if row.get("tracking_status","").casefold()!="interested":continue
        elif not posting_freshness.available(row,today):continue
        seen.add(key);output.append(row)
    return output

@app.get("/api/jobs")
def jobs(response:Response,saved:bool=False,user=Depends(authorized)):
    response.headers["Cache-Control"]="private, no-store"
    cachekey="saved" if saved else "jobs"
    with _lock:
        cached=_cache.get(cachekey)
        if cached and time.monotonic()-cached[0]<120:return cached[1]
        try:
            rows=browse_rows(company_rows(sheet.connect()),datetime.now(timezone.utc).date(),saved)
        except Exception:
            raise HTTPException(503,"Job data temporarily unavailable")
        result={"columns":sheet.COMPANY_JOB_HEADERS,"rows":rows,"updated_at":datetime.now(timezone.utc).isoformat()}
        _cache[cachekey]=(time.monotonic(),result)
        return result

class StatusPatch(BaseModel):
    company:str
    job_key:str
    expected_status:str
    tracking_status:str

@app.patch("/api/jobs/status")
def update_status(body:StatusPatch,user=Depends(authorized)):
    if body.tracking_status not in STATUS_VALUES or not allowed_transition(body.expected_status,body.tracking_status):
        raise HTTPException(422,"Invalid status transition; application history cannot be reset")
    with _lock:
        try:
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
                if row.get("status") not in ("Active","Pending verification") or eligibility.stored_reason(row) or row.get("sponsorship")=="Not available":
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
            # One Sheets values batch for existing status cells. New applications
            # are registered by the existing scheduled sync, which preserves dates and notes.
            sh.values_batch_update({"valueInputOption":"RAW","data":patches})
            _cache.clear()
        except HTTPException:raise
        except Exception:raise HTTPException(503,"Status update unavailable; reload before retrying")
    return {"saved":True,"tracking_status":body.tracking_status,"register_pending":not reg and body.tracking_status in TRACKED}

dist=Path(__file__).resolve().parent / "frontend" / "dist"
if dist.is_dir():
    app.mount("/",StaticFiles(directory=dist,html=True),name="frontend")
