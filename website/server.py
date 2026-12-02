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
from tracker import sheet, posting_freshness

app = FastAPI(title="Private Job Tracker", docs_url=None, redoc_url=None, openapi_url=None)
bearer = HTTPBearer(auto_error=False)
VIEWS = {"matches":"Top Matches", "digest":"Daily Job Digest", "applications":"Application Tracker",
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

dist=Path(__file__).resolve().parent / "frontend" / "dist"
if dist.is_dir():
    app.mount("/",StaticFiles(directory=dist,html=True),name="frontend")
