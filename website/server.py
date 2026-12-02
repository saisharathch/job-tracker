"""Private read-only website API. No tracker collection or write operations."""
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from fastapi import FastAPI, Depends, HTTPException, Response
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.staticfiles import StaticFiles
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

dist=Path(__file__).resolve().parent / "frontend" / "dist"
if dist.is_dir():
    app.mount("/",StaticFiles(directory=dist,html=True),name="frontend")
