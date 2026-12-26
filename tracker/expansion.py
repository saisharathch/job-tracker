"""Bounded expansion of established product-company Greenhouse boards.

A token is only a candidate until the provider's board metadata identifies the
employer AND the existing full-description production adapter succeeds.
No Tavily requests; never re-enable disabled companies.
"""
import re
from datetime import datetime,timezone,timedelta
from . import sheet
from .board_integrity import complete_board
from .collection_outcome import source_hold

CANDIDATES=[
    ("Instacart","instacart"),("Coupang","coupang"),("Shipt","shipt"),
    ("Gopuff","gopuff"),("Carvana","carvana"),("ThredUp","thredup"),
    ("The RealReal","therealreal"),("Warby Parker","warbyparker"),
    ("Peloton","peloton"),("WHOOP","whoop"),("Poshmark","poshmark"),
    ("Plaid","plaid"),("Brex","brex"),("SoFi","sofi"),("Upstart","upstart"),
    ("Marqeta","marqeta"),("Wealthfront","wealthfront"),("Betterment","betterment"),
    ("LendingClub","lendingclub"),("NerdWallet","nerdwallet"),
    ("Toast","toast"),("Box","box"),("Asana","asana"),("MongoDB","mongodb"),
    ("Elastic","elastic"),("Contentful","contentful"),("Algolia","algolia"),
    ("Datadog","datadog"),("Cloudflare","cloudflare"),("Confluent","confluent"),
    ("Nutanix","nutanix"),("Rubrik","rubrik"),("Fivetran","fivetran"),
    ("Samsara","samsara"),("Amplitude","amplitude"),("Braze","braze"),
    ("Okta","okta"),("Procore","procore"),("ServiceTitan","servicetitan"),
    ("Docusign","docusign"),("GoodRx","goodrx"),("Spring Health","springhealth"),
    ("Hims & Hers","himsandhers"),("Oscar Health","oscar"),("Ro","ro"),
    ("ShipBob","shipbob"),("Shippo","shippo"),("Yelp","yelp"),
    ("Duolingo","duolingo"),("Udemy","udemy"),
    ("Redfin","redfin"),("Opendoor","opendoor"),("BigCommerce","bigcommerce"),
    ("Squarespace","squarespace"),("Recharge","recharge"),("Yotpo","yotpo"),
    ("Relativity","relativity"),("Smartsheet","smartsheet"),
]
# Exact normalized board names plus explicitly known brand spellings.
ALIASES={
    "oscarhealth":{"oscar"},
    "himsandhers":{"himshers","himsandhershealth"},
    "instacart":{"instacartcareers"},
    "coupang":{"coupanginc"},
    "docusign":{"docusigninc"},
}
HEADERS=["company","ats_type","board_token","last_attempt_utc","outcome","listings","next_attempt_utc"]
MAX_ATTEMPTS=3
MAX_COMPANIES=85

def normalize(value):
    return re.sub(r"[^a-z0-9]","",str(value or "").casefold().replace("&","and"))

def identity_ok(company,metadata):
    if not isinstance(metadata,dict): return False
    expected=normalize(company)
    actual=normalize(metadata.get("name"))
    return bool(actual and actual in ({expected}|ALIASES.get(expected,set())))

def candidate_pool():
    from .catalog import rows
    from .onboard import BATCH
    candidates=list(CANDIDATES)
    used={normalize(n) for n,_ in candidates+BATCH}
    tokens={t.casefold() for _,t in candidates+BATCH}
    for name,_,ats,token,*_ in rows():
        if ats=="greenhouse" and normalize(name) not in used and token.casefold() not in tokens:
            candidates.append((name,token))
            used.add(normalize(name)); tokens.add(token.casefold())
    return candidates

def pick(existing,history,now,limit=MAX_ATTEMPTS):
    names={normalize(c["company"]) for c in existing}
    tokens={c["board_token"].casefold() for c in existing if c["ats_type"]=="greenhouse"}
    if len(names)>=MAX_COMPANIES:return []
    due=[]
    for i,(name,token) in enumerate(candidate_pool()):
        if normalize(name) in names or token.casefold() in tokens or source_hold(name,"greenhouse",token):continue
        old=history.get(name,{})
        if old.get("next_attempt_utc","")>now.isoformat():continue
        due.append((old.get("last_attempt_utc",""),i,name,token))
    return [(n,t) for _,_,n,t in sorted(due)[:min(limit,MAX_COMPANIES-len(names))]]

def metadata(token):
    import requests
    response=requests.get("https://boards-api.greenhouse.io/v1/boards/"+token,
                          headers={"User-Agent":"job-tracker/1.0"},timeout=(5,10),allow_redirects=False)
    if response.status_code!=200:
        raise RuntimeError("Board metadata HTTP "+str(response.status_code))
    return response.json()

def validate_jobs(jobs,token):
    if not complete_board(jobs):return False
    return all(j.ats=="greenhouse" and j.token==token and j.id and j.title and
               j.url.startswith("https://") and j.description.strip() for j in jobs)

def run(sh,companies_ws,fetch,existing,now=None,probe=metadata):
    now=now or datetime.now(timezone.utc)
    ws=sheet._get_or_create(sh,"Expansion log",HEADERS)
    values=ws.get_all_values()
    if not values or values[0]!=HEADERS:raise ValueError("Expansion log header mismatch")
    history={r[0]:dict(zip(HEADERS,r)) for r in values[1:] if r}
    selected=pick(existing,history,now)
    ready=[]; jobs={}; records=[]
    for name,token in selected:
        count=0; outcome="Deferred"
        delay=7
        try:
            if not identity_ok(name,probe(token)):
                outcome="Employer identity not confirmed"
            else:
                found=fetch("greenhouse",token,name)
                count=len(found)
                if not validate_jobs(found,token):
                    outcome="Empty or incomplete board; not enabled"
                else:
                    ready.append([name,"https://job-boards.greenhouse.io/"+token,"greenhouse",token,"TRUE"])
                    jobs[name]=found
                    outcome="Employer and production adapter validated"
                    delay=365
        except Exception as exc:
            outcome="Deferred: "+type(exc).__name__
        records.append([name,"greenhouse",token,now.isoformat(),outcome,count,(now+timedelta(days=delay)).isoformat()])
        print(f"Expansion {name}: {outcome}; {count} listings",flush=True)
    if ready:
        # Registration is append-only and uses the same schema as the original batch.
        companies_ws.append_rows(ready,value_input_option="RAW")
    if records:
        ws.append_rows(records,value_input_option="RAW")
    print(f"Company expansion: attempted={len(selected)}, enabled={len(ready)}, cap={MAX_COMPANIES}",flush=True)
    return jobs


