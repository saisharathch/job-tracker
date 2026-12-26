"""Candidate company catalog. Entries require live verification before enabling."""
GROUPS = {
    "greenhouse": """DoorDash:doordash;Instacart:instacart;Chime:chime;Affirm:affirm;Brex:brex;Plaid:plaid;Gusto:gusto;SoFi:sofi;Oscar Health:oscar;Etsy:etsy;Coupang:coupang;Toast:toast;Marqeta:marqeta;Braze:braze;Amplitude:amplitude;Box:box;Asana:asana;Okta:okta;MongoDB:mongodb;Elastic:elastic;Datadog:datadog;Cloudflare:cloudflare;Confluent:confluent;Nutanix:nutanix;Rubrik:rubrik;Fivetran:fivetran;Samsara:samsara;Squarespace:squarespace;Yelp:yelp;Duolingo:duolingo;Udemy:udemy;Shipt:shipt;Gopuff:gopuff;ThredUp:thredup;Poshmark:poshmark;StockX:stockx;Faire:faire;Flexport:flexport;ShipBob:shipbob;Redfin:redfin;Opendoor:opendoor;Carvana:carvana;The RealReal:therealreal;Warby Parker:warbyparker;Peloton:peloton;Oura:oura;WHOOP:whoop;Hims & Hers:himsandhers;GoodRx:goodrx;Ro:ro;Headspace:headspace;Spring Health:springhealth;One Medical:onemedical;Upstart:upstart;LendingClub:lendingclub;Wealthfront:wealthfront;Betterment:betterment;Rocket Money:rocketmoney;Achieve:achieve;NerdWallet:nerdwallet;Klaviyo:klaviyo;BigCommerce:bigcommerce;Contentful:contentful;Algolia:algolia;Yotpo:yotpo;Recharge:recharge;Attentive:attentive;Shippo:shippo;Loop Returns:loopreturns;Rokt:rokt;NexHealth:nexhealth;Procore:procore;ServiceTitan:servicetitan;Smartsheet:smartsheet;Docusign:docusign;Relativity:relativity;HealthVerity:healthverity""",
    "ashby": """Upgrade:upgrade;Mercury:mercury;Deel:deel;Airtable:airtable;Notion:notion;Retool:retool;Glean:glean;Attio:attio;PostHog:posthog;Abridge:abridge;Vercel:vercel;Supabase:supabase;Ashby:ashby;Linear:linear;Clay:clay;Flock Safety:flocksafety""",
    "lever": """Zipline:zipline;Nuro:nuro"""
}
# Confirmed public employer pages, not necessarily working extraction endpoints.
OFFICIAL = [
    ("Coursera", "https://careers.coursera.com/jobs/search/careers"),
    ("Walmart", "https://careers.walmart.com/us/en/home/careers-areas/technology/software-engineering-and-architecture"),
    ("Target", "https://corporate.target.com/careers/career-areas/corporate/target-tech"),
    ("Costco", "https://careers.costco.com/jobs"),
    ("Home Depot", "https://careers.homedepot.com/career-areas/technology/"),
    ("Lowe's", "https://talent.lowes.com/us/en/software-engineering-jobs/"),
    ("Wayfair", "https://www.wayfair.com/careers/jobs/?teamIds=1"),
    ("Nordstrom", "https://careers.nordstrom.com/"),
]
# Employer names only: official URLs must be verified before onboarding.
RESEARCH = """Best Buy;Sam's Club;IKEA;Kroger;Albertsons;Publix;H-E-B;Aldi;Whole Foods Market;Trader Joe's;Macy's;Gap;Kohl's;Nike;Adidas;Lululemon;TJX;Ross Stores;Burlington;Dollar General;Dollar Tree;Dick's Sporting Goods;Academy Sports + Outdoors;REI;Petco;PetSmart;Ulta Beauty;Sephora;Williams-Sonoma;RH;Tractor Supply;AutoZone;O'Reilly Auto Parts;Advance Auto Parts;CarMax;Ford;General Motors;Rivian;Polaris;Harley-Davidson;eBay;Shopify;QVC;HSN;Staples;Office Depot;Walgreens;CVS Health;McKesson;Cardinal Health;Cencora;Epic;GE HealthCare;Medtronic;Abbott;Dexcom;ResMed;Stryker;Boston Scientific;Baxter;UnitedHealth Group;Elevance Health;Cigna;Humana;PayPal;Fiserv;FIS;Global Payments;Visa;Mastercard;American Express;Discover;Capital One;Synchrony;Ally;Fidelity Investments;Charles Schwab;Intuit;Workday;ServiceNow;Salesforce;Atlassian;HubSpot;Zendesk;UKG;ADP;Paychex;Paycom;Paylocity;Guidewire;Tyler Technologies;SAS;Esri;Trimble;Autodesk;Bentley Systems;PTC;Ansys;Blue Yonder;Manhattan Associates;Epicor;Infor;SPS Commerce;Expedia Group;Booking.com;Marriott;Hilton;Hyatt;IHG;Southwest Airlines;Delta Air Lines;United Airlines;American Airlines;FedEx;UPS;DHL;Ryder;XPO;GXO Logistics;C.H. Robinson;J.B. Hunt;U-Haul;Enterprise Mobility;Hertz;Avis Budget Group;Garmin;H&R Block;Hallmark;Cerner;T-Mobile;Comcast;Charter Communications;Verizon;AT&T;Sonos;Bose;Cricut;Logitech;GoPro;Fitbit"""
EXCLUDED = {"amazon","apple","google","alphabet","meta","facebook","netflix","microsoft","nvidia","twitch","whole foods market","one medical","fitbit","cerner"}
BASE = {"greenhouse":"https://job-boards.greenhouse.io/", "ashby":"https://jobs.ashbyhq.com/", "lever":"https://jobs.lever.co/"}
def rows():
    result=[]
    for ats, group in GROUPS.items():
        for pair in group.split(";"):
            name, token = map(str.strip, pair.split(":",1))
            result.append([name, BASE[ats]+token, ats, token, "FALSE", "Candidate URL; verify employer and board before enabling"])
    for name, url in OFFICIAL:
        result.append([name, url, "", "", "FALSE", "Official careers page verified; extraction adapter pending"])
    known = {r[0].casefold() for r in result}
    for name in RESEARCH.split(";"):
        if name.casefold() not in known and name.casefold() not in EXCLUDED:
            result.append([name, "", "", "", "FALSE", "Research needed: official careers URL and ATS"])
    return [r for r in result if r[0].casefold() not in EXCLUDED]

def publish(sh):
    from . import sheet
    headers=["company","candidate_careers_url","ats_type","board_token","enabled","verification"]
    ws=sheet._get_or_create(sh,"Company catalog",headers)
    old=ws.get_all_values()
    if old[0]!=headers:
        raise ValueError("Company catalog header mismatch")
    existing={r[0].casefold() for r in old[1:] if r}
    target = {r[0].casefold(): r for r in rows()}
    changes = []
    for i, r in enumerate(old[1:], 2):
        if not r or len(r)<6 or r[4].upper() == "TRUE":
            continue
        key = r[0].casefold()
        if key not in target:
            changes.append({"range": f"F{i}", "values": [["Out of current product/retail focus; retained for history"]]})
        elif (target[key][5].startswith("Official careers page") or key == "upgrade") and r[1:4] != target[key][1:4]:
            changes.append({"range": f"B{i}:F{i}", "values": [target[key][1:]]})
    if changes:
        ws.batch_update(changes, value_input_option="RAW")
    new=[r for r in target.values() if r[0].casefold() not in existing]
    if new:
        ws.append_rows(new,value_input_option="RAW")

def validate_candidates(sh, limit=10):
    """Probe candidate board endpoints, never enable a guessed employer automatically."""
    from .adapters import _get_json
    from .collection_outcome import source_hold
    ws = sh.worksheet("Company catalog")
    records = ws.get_all_values()[1:]
    checks = 0
    updates = []
    preferred = {r[0].casefold() for r in rows()}
    for i, row in enumerate(records, 2):
        if checks >= limit:
            break
        if len(row) < 6 or row[0].casefold() not in preferred or not row[5].startswith("Candidate URL;"):
            continue
        name, url, ats, token = row[:4]
        if not token or ats not in BASE:
            continue
        if hold := source_hold(name, ats, token):
            updates.append({"range": f"F{i}", "values": [[hold]]})
            continue
        checks += 1
        try:
            if ats == "greenhouse":
                data = _get_json(f"https://boards-api.greenhouse.io/v1/boards/{token}/jobs")
                count = len(data["jobs"])
            elif ats == "ashby":
                data = _get_json(f"https://api.ashbyhq.com/posting-api/job-board/{token}")
                count = len(data["jobs"])
            else:
                data = _get_json(f"https://api.lever.co/v0/postings/{token}", mode="json")
                if not isinstance(data, list):
                    raise ValueError("Unexpected board response")
                count = len(data)
            result = f"Board reachable ({count} listings); employer identity needs confirmation"
        except Exception as exc:
            result = f"Board check failed ({type(exc).__name__}); review or reset to Candidate URL; retry"
        updates.append({"range": f"F{i}", "values": [[result]]})
    if updates:
        ws.batch_update(updates, value_input_option="RAW")
