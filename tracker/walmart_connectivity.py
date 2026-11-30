"""Standalone diagnostic, never imports spreadsheet publishing or reuses browser sessions."""
import json
import os
import urllib.request
import urllib.error
from .walmart_capture import parse_response, candidates

URL = "https://careers.walmart.com/api/graphql"
MAX_BYTES = 8 * 1024 * 1024

def test_pages(payloads):
    seen = []
    for index, payload in enumerate(payloads):
        req = urllib.request.Request(URL, data=json.dumps(payload).encode(),
            headers={"Content-Type":"application/json","Accept":"application/json",
                     "User-Agent":"job-tracker-diagnostic/1.0"}, method="POST")
        # No redirects, cookies, browser impersonation, or automatic retry.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, *args, **kwargs):
                return None
        try:
            with urllib.request.build_opener(NoRedirect()).open(req, timeout=20) as response:
                raw = response.read(MAX_BYTES + 1)
                if len(raw)>MAX_BYTES:
                    raise ValueError("Response exceeds size limit")
                records, meta = parse_response(json.loads(raw))
        except urllib.error.HTTPError as exc:
            print(f"Page {index+1}: HTTP {exc.code}; stopped without retry")
            if exc.code==429:
                print("Rate limit received; respect server cooldown before any authorized retry.")
            return False
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError, TypeError) as exc:
            print("Diagnostic stopped:", type(exc).__name__)
            return False
        if meta["page"]!=index or not records:
            print("Unexpected page number or empty result; stopping.")
            return False
        ids={str(row.get("job_id","")) for row in records if isinstance(row,dict)}
        if "" in ids or len(ids)!=len(records):
            print("Missing or duplicate requisition IDs; stopping.")
            return False
        _, stats=candidates(records)
        print(f"Page {index+1}: total={meta['total']} page_size={meta['page_size']} returned={len(records)} candidates={stats['candidates']}")
        seen.append(ids)
    overlap=len(seen[0]&seen[1])
    print(f"Cross-page overlap: {overlap}; distinct pages: {seen[0]!=seen[1]}")
    return overlap==0

def main():
    if os.environ.get("AUTHORIZED_LIVE")!="true":
        print("Live search skipped: no explicit authorization selected. Offline parser tests are the default.")
        return
    raw=os.environ.get("WALMART_AUTHORIZED_PAYLOADS","")
    if not raw:
        raise SystemExit("No approved session-free request payloads configured. No network request made.")
    try:
        payloads=json.loads(raw)
        if not isinstance(payloads,list) or len(payloads)!=2 or not all(isinstance(p,dict) for p in payloads):
            raise ValueError()
        # This workflow is for Walmart-approved requests, never a copied browser session.
        forbidden={"thread_id","threadid","cookie","cookies","authorization","sessionid","session_id","token","access_token","headers"}
        def check(obj):
            if isinstance(obj,dict):
                return all(k.lower() not in forbidden and check(v) for k,v in obj.items())
            if isinstance(obj,list):
                return all(check(v) for v in obj)
            return True
        if not check(payloads):
            raise ValueError()
    except (ValueError,TypeError):
        raise SystemExit("Invalid or session-bearing payloads; no network request made.")
    if not test_pages(payloads):
        raise SystemExit(1)

if __name__=="__main__":
    main()
