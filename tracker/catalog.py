"""Candidate company catalog. Entries require live verification before enabling."""
GROUPS = {
    "greenhouse": """Airbnb:airbnb;Databricks:databricks;Discord:discord;Figma:figma;Cloudflare:cloudflare;Datadog:datadog;Robinhood:robinhood;Coinbase:coinbase;Reddit:reddit;Pinterest:pinterest;Dropbox:dropbox;Twilio:twilio;Okta:okta;MongoDB:mongodb;Elastic:elastic;GitLab:gitlab;HashiCorp:hashicorp;Confluent:confluent;Snowflake:snowflake;Nutanix:nutanix;Box:box;Asana:asana;DoorDash:doordash;Instacart:instacart;Lyft:lyft;Chime:chime;Affirm:affirm;Brex:brex;Plaid:plaid;Gusto:gusto;SoFi:sofi;Oscar Health:oscar;Duolingo:duolingo;Coursera:coursera;Udemy:udemy;Wayfair:wayfair;Etsy:etsy;Yelp:yelp;Vimeo:vimeo;Squarespace:squarespace;HackerRank:hackerrank;Scale AI:scaleai;Anduril:andurilindustries;Samsara:samsara;Sentry:sentry;Cockroach Labs:cockroachlabs;Pure Storage:purestorage;Amplitude:amplitude;Braze:braze;Rubrik:rubrik;Fivetran:fivetran;Marqeta:marqeta;Toast:toast;Block:block;Coupang:coupang;Gong:gong;Clari:clari;Rippling:rippling;Twitch:twitch;Cruise:cruise""",
    "ashby": """OpenAI:openai;Anthropic:anthropic;Perplexity:perplexity;Notion:notion;Linear:linear;Vercel:vercel;Supabase:supabase;Retool:retool;Cursor:cursor;Replit:replit;Mercury:mercury;Deel:deel;Clay:clay;Cohere:cohere;Runway:runway;ElevenLabs:elevenlabs;Hugging Face:huggingface;Together AI:togetherai;Anyscale:anyscale;Modal:modal;Neon:neon;Pinecone:pinecone;Weaviate:weaviate;Chroma:chroma;Sourcegraph:sourcegraph;LangChain:langchain;LlamaIndex:llamaindex;Abridge:abridge;Harvey:harvey;Sierra:sierra;Glean:glean;Airtable:airtable;Ashby:ashby;Attio:attio;Cal.com:cal.com;PostHog:posthog;Flock Safety:flocksafety;Applied Intuition:appliedintuition;Devin: cognition""",
    "lever": """Spotify:spotify;Netflix:netflix;Shield AI:shieldai;Zoox:zoox;Nuro:nuro;Aurora:aurora;NVIDIA:nvidia;Roblox:roblox;Zipline:zipline;WeRide:weride"""
}
BASE = {"greenhouse":"https://job-boards.greenhouse.io/", "ashby":"https://jobs.ashbyhq.com/", "lever":"https://jobs.lever.co/"}
def rows():
    result=[]
    for ats, group in GROUPS.items():
        for pair in group.split(";"):
            name, token = map(str.strip, pair.split(":",1))
            result.append([name, BASE[ats]+token, ats, token, "FALSE", "Candidate URL; verify employer and board before enabling"])
    return result

def publish(sh):
    from . import sheet
    headers=["company","candidate_careers_url","ats_type","board_token","enabled","verification"]
    ws=sheet._get_or_create(sh,"Company catalog",headers)
    old=ws.get_all_values()
    if old[0]!=headers:
        raise ValueError("Company catalog header mismatch")
    existing={r[0].casefold() for r in old[1:] if r}
    new=[r for r in rows() if r[0].casefold() not in existing]
    if new:
        ws.append_rows(new,value_input_option="RAW")

def validate_candidates(sh, limit=10):
    """Probe candidate board endpoints, never enable a guessed employer automatically."""
    from .adapters import _get_json
    ws = sh.worksheet("Company catalog")
    records = ws.get_all_values()[1:]
    checks = 0
    updates = []
    for i, row in enumerate(records, 2):
        if checks >= limit:
            break
        if len(row) < 6 or not row[5].startswith("Candidate URL;"):
            continue
        name, url, ats, token = row[:4]
        if not token or ats not in BASE:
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
