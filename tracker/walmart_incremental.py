"""Walmart-only incremental Workday search; durable state lives in private Sheets."""
import json
import re
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from dataclasses import asdict
import requests
from . import workday, sheet, filters, config, chewy
from .adapters import Job, clean_html
from .matcher import find_salary

SEARCHES = ("software engineer", "software developer", "frontend engineer",
            "backend engineer", "full stack", "application developer", "web developer",
            "java developer", "python developer", "react developer", "UI engineer", "API engineer")
PAGE_BUDGET = 8
DETAIL_BUDGET = 20
TTL = 7*86400
TAB = "Workday checkpoint"
HEADERS = ["Walmart incremental state v1"]

class Deferred(Exception):
    def __init__(self, seconds):
        self.seconds = seconds

def request(method, url, **kwargs):
    time.sleep(2)
    response = requests.request(method, url, timeout=15, allow_redirects=False,
        headers={"User-Agent":"job-tracker/1.0","Accept":"application/json"}, **kwargs)
    if response.status_code == 429:
        value = response.headers.get("Retry-After","")
        try:
            delay = float(value)
        except ValueError:
            try:
                delay = (parsedate_to_datetime(value)-datetime.now(timezone.utc)).total_seconds()
            except (ValueError,TypeError,OverflowError):
                delay = 3600
        raise Deferred(max(3600,delay))
    response.raise_for_status()
    if response.status_code != 200:
        raise ValueError("Unexpected Workday response")
    return response.json()

def is_priority(path, entry, priority_ids):
    # Only use paths actually returned by Workday; never synthesize detail URLs.
    ids = set(re.findall(r"(?<![A-Za-z0-9])R-\d+(?!\d)", path.upper()))
    ids.update(str(x).upper() for x in entry.get("bulletFields",[]) if isinstance(x,str))
    return bool(ids.intersection(priority_ids))

def prioritize(queue, priority_ids):
    return sorted(queue.items(), key=lambda pair: not is_priority(pair[0],pair[1],priority_ids))

def initial():
    return {"query":0,"offset":0,"queue":{},"cache":{},"cooldown":0,"cycle":0}

def collect(token, state, get=request, now=None, page_budget=PAGE_BUDGET, detail_budget=DETAIL_BUDGET, priority_ids=()):
    now = time.time() if now is None else now
    host, tenant, site = workday.parse_board(token)
    root = "https://"+host
    base = f"{root}/wday/cxs/{tenant}/{site}"
    jobs = {}
    stats = dict(pages=0, listings=0, duplicate_paths=0, title_excluded=0,
                 details=0, cached=0, non_us=0, closed=0, incomplete=0, deferred=0)
    # Keep recent cache only. Never emit unseen cached jobs as freshly observed.
    state["cache"] = {k:v for k,v in state["cache"].items() if now-v["at"] < TTL}
    if now < state["cooldown"]:
        stats["deferred"]=1
        stats["reason"]="saved cooldown"
        stats["resume_utc"]=datetime.fromtimestamp(state["cooldown"],timezone.utc).isoformat()
        return [], stats
    def eligible(title):
        return not chewy.EXCLUDE.search(title) and bool(re.search(
            r"\b(?:software|front[- ]?end|back[- ]?end|full[- ]?stack|web|application|ui|api|sde|swe|java|python|react|javascript)\b", title,re.I))
    try:
        # Bound backlog so details are not starved; finish one full search cycle before restarting.
        for _ in range(page_budget if not state["queue"] else 0):
            if len(state["queue"]) >= 80:
                break
            q = SEARCHES[state["query"]]
            offset = state["offset"]
            data = get("POST",base+"/jobs",json={"appliedFacets":{},"limit":20,"offset":offset,"searchText":q})
            entries, total = data["jobPostings"], int(data["total"])
            if not entries and offset < total:
                raise ValueError("Incomplete Workday page")
            stats["pages"] += 1
            stats["listings"] += len(entries)
            for entry in entries:
                path = entry["externalPath"]
                if not path.startswith("/job/") or any(x in path for x in ("..","?","#")):
                    raise ValueError("Invalid detail path")
                if not eligible(entry.get("title","")):
                    stats["title_excluded"]+=1
                    continue
                if path in state["queue"]:
                    stats["duplicate_paths"]+=1
                else:
                    state["queue"][path] = entry
            state["offset"] += len(entries)
            if state["offset"] >= total:
                state["query"] += 1
                state["offset"] = 0
                if state["query"] == len(SEARCHES):
                    state["query"]=0
                    state["cycle"]+=1
                    break
        # Drain oldest queued listings; cache only complete details.
        for path, entry in prioritize(state["queue"], priority_ids):
            if stats["details"] >= detail_budget:
                break
            cached=state["cache"].get(path)
            if cached and not is_priority(path, entry, priority_ids):
                stats["cached"]+=1
                job=Job(**cached["job"])
                jobs[job.key]=job
                del state["queue"][path]
                continue
            stats["details"]+=1
            info=get("GET",base+path)["jobPostingInfo"]
            desc=clean_html(info.get("jobDescription"))
            jid=str(info.get("jobReqId") or "")
            if info.get("canApply") is False:
                stats["closed"]+=1
            elif is_priority(path, entry, priority_ids) and (info.get("canApply") is not True or jid.upper() not in priority_ids):
                stats["incomplete"]+=1
            elif not desc or not jid:
                stats["incomplete"]+=1
            else:
                loc=info.get("location") or entry.get("locationsText") or ""
                country=((info.get("jobRequisitionLocation") or {}).get("country") or {}).get("alpha2Code","")
                if country and country.upper()!="US":
                    stats["non_us"]+=1
                else:
                    if country.upper()=="US":
                        loc+=", United States"
                    posted=str(info.get("startDate") or "")[:10]
                    try:
                        datetime.strptime(posted,"%Y-%m-%d")
                    except ValueError:
                        posted=""
                    job=Job("workday",workday.token_for(token),"Walmart",jid,info.get("title") or entry.get("title",""),
                            loc,"",find_salary(desc),posted,root+"/"+site+path,desc,
                            "remote" in (loc+" "+str(info.get("remoteType",""))).lower())
                    jobs[job.key]=job
                    state["cache"][path]={"at":now,"job":asdict(job)}
            del state["queue"][path]
    except Deferred as exc:
        state["cooldown"]=time.time()+exc.seconds if now > 1000000000 else now+exc.seconds
        stats["deferred"]=1
        stats["reason"]="HTTP 429"
        stats["resume_utc"]=datetime.fromtimestamp(state["cooldown"],timezone.utc).isoformat()
    except (requests.RequestException,ValueError,KeyError,TypeError) as exc:
        stats["deferred"]=1
        state["cooldown"]=now+3600
        stats["reason"]=type(exc).__name__ + ": " + str(exc)[:240]
        stats["resume_utc"]=datetime.fromtimestamp(state["cooldown"],timezone.utc).isoformat()
        print("Walmart incremental collection deferred:",stats["reason"],flush=True)
    return list(jobs.values()),stats

def load(sh):
    ws=sheet._get_or_create(sh,TAB,HEADERS)
    rows=ws.get_all_values()
    if not rows or rows[0]!=HEADERS:
        raise ValueError("Checkpoint header mismatch")
    state=json.loads("".join(r[0] for r in rows[1:] if r)) if len(rows)>1 else initial()
    if not set(initial()).issubset(state):
        raise ValueError("Invalid checkpoint")
    return ws,state,len(rows)

def save(ws,state,old_count):
    # Single values update: no clearing before writing; chunks below Sheets cell limit.
    raw=json.dumps(state,ensure_ascii=True,separators=(",",":"))
    chunks=[raw[i:i+30000] for i in range(0,len(raw),30000)]
    rows=[HEADERS]+[[c] for c in chunks]
    rows += [[""] for _ in range(max(0,old_count-len(rows)))]
    if len(rows)>ws.row_count:
        ws.resize(rows=len(rows)+100)
    ws.update(rows,"A1",value_input_option="RAW")
    ws.hide()
