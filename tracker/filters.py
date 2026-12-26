"""Location (US-only) and visa-sponsorship filters. Pure functions."""
import re

_STATES = ("Alabama|Alaska|Arizona|Arkansas|California|Colorado|Connecticut|Delaware|Florida|Georgia|"
           "Hawaii|Idaho|Illinois|Indiana|Iowa|Kansas|Kentucky|Louisiana|Maine|Maryland|Massachusetts|"
           "Michigan|Minnesota|Mississippi|Missouri|Montana|Nebraska|Nevada|New Hampshire|New Jersey|"
           "New Mexico|New York|North Carolina|North Dakota|Ohio|Oklahoma|Oregon|Pennsylvania|"
           "Rhode Island|South Carolina|South Dakota|Tennessee|Texas|Utah|Vermont|Virginia|Washington|"
           "West Virginia|Wisconsin|Wyoming|District of Columbia")
_CITIES = ("San Francisco|Seattle|Austin|Boston|Chicago|Los Angeles|Denver|Atlanta|Miami|Dallas|Houston|"
           "Portland|San Diego|San Jose|Palo Alto|Mountain View|Sunnyvale|Menlo Park|Redwood City|"
           "Brooklyn|Philadelphia|Phoenix|Pittsburgh|Raleigh|Salt Lake City|Minneapolis|Detroit|Nashville|"
           "Charlotte|Boulder|Santa Clara|Oakland|Irvine|Cupertino|Bellevue|Kirkland|Washington,? D\\.?C\\.?|"
           "Arlington|Reston|McLean|Cambridge, MA|Durham|Columbus|Cleveland|Indianapolis|Kansas City|St\\.? Louis|"
           "Orlando|Tampa|Las Vegas|Sacramento|San Mateo|South San Francisco|Santa Monica|Playa Vista|Chandler")
_ABBR = ("AL|AK|AZ|AR|CA|CO|CT|DE|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|"
         "NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY|DC")
_FOREIGN = ("Canada|Toronto|Vancouver|Montreal|Ottawa|Calgary|United Kingdom|UK|London|England|Scotland|"
            "Ireland|Dublin|Germany|Berlin|Munich|France|Paris|Spain|Madrid|Barcelona|Netherlands|Amsterdam|"
            "India|Bengaluru|Bangalore|Hyderabad|Pune|Mumbai|Delhi|Gurgaon|Gurugram|Chennai|Noida|Singapore|"
            "Australia|Sydney|Melbourne|Japan|Tokyo|China|Beijing|Shanghai|Israel|Tel Aviv|Brazil|"
            "S[aã]o Paulo|Mexico|Argentina|Buenos Aires|Poland|Warsaw|Krakow|Portugal|Lisbon|Sweden|Stockholm|"
            "Denmark|Copenhagen|Norway|Oslo|Finland|Helsinki|Switzerland|Zurich|Austria|Vienna|Italy|Milan|"
            "Rome|Romania|Bucharest|Ukraine|Estonia|Tallinn|Lithuania|Vilnius|Serbia|Belgrade|Turkey|Istanbul|"
            "UAE|Dubai|Abu Dhabi|Saudi|South Africa|Cape Town|Nigeria|Lagos|Kenya|Nairobi|Egypt|Cairo|"
            "Philippines|Manila|Vietnam|Ho Chi Minh|Indonesia|Jakarta|Malaysia|Kuala Lumpur|Thailand|Bangkok|"
            "Korea|Seoul|Taiwan|Taipei|Hong Kong|New Zealand|Auckland|Colombia|Bogot[aá]|Chile|Santiago|"
            "Peru|Lima|Costa Rica|EMEA|APAC|LATAM|Europe|Asia")

US_WORD = re.compile(r"\bUnited States(?: of America)?\b|\bU\.?S\.?A?\b(?!\.? ?(?:and|or)\b)", re.I)
US_WORD_CS = re.compile(r"\b(?:USA|U\.S\.A?\.?|US)\b")
US_NAMES = re.compile(rf"\b(?:{_STATES}|{_CITIES})\b")
US_ABBR = re.compile(rf"(?:,|\s-|\(|/)\s*(?:{_ABBR})\b")
FOREIGN = re.compile(rf"\b(?:{_FOREIGN})\b", re.I)
GENERIC_REMOTE = re.compile(r"^\W*(?:remote|anywhere|distributed|hybrid)?\W*$", re.I)


def location_ok(loc: str) -> bool:
    """True = keep. US signal -> keep; clearly foreign -> drop; unknown/plain 'Remote' -> keep."""
    s = (loc or "").strip()
    if not s or GENERIC_REMOTE.match(s):
        return True
    if re.search(r"\bUnited States\b", s, re.I) or US_WORD_CS.search(s) or US_NAMES.search(s):
        return True
    if FOREIGN.search(s):
        return False
    return True   # unknown place: keep rather than silently lose a possible US job


# ---- Visa sponsorship ----------------------------------------------------------
_W = r"(?:[\w'’-]+\s+){0,%d}"
_NEG = [
    # "no visa sponsorship", "without sponsorship", "not offer immigration sponsorship"
    rf"\b(?:no|not|without)\s+{_W % 4}(?:visa|immigration|h-?1b|employment|work)\s+sponsorship",
    rf"\bwithout\s+{_W % 5}sponsorship",
    # "unable to sponsor", "do not sponsor", "will not provide sponsorship", "cannot sponsor"
    rf"\b(?:unable|not able|cannot|can't|can not|will not|won't|do not|don't|does not|doesn't|"
    rf"is not able|are not able|not in a position)\s+{_W % 4}sponsor",
    # "sponsorship is not available / not offered"
    r"\bsponsorship[^.\n]{0,40}?\bnot\s+(?:available|offered|provided|supported|possible|included)",
    r"\bnot\s+(?:eligible|available)\s+for\s+(?:\w+\s+){0,2}sponsorship",
    # candidate must not need sponsorship
    rf"\b(?:not|never)\s+(?:now\s+or\s+in\s+the\s+future\s+|currently\s+or\s+in\s+the\s+future\s+)?"
    rf"(?:require|need)\s+{_W % 3}sponsorship",
    rf"\b(?:without|not\s+requiring)\s+{_W % 4}(?:visa|immigration)",
]
_NEG += [
    r"\b(?:visa|immigration|employment|work visa)\s+sponsorship\s*[:–-]\s*(?:no|none|unavailable|not available)\b",
    r"\b(?:visa|immigration|employment)\s+sponsorship\s+(?:will|can)\s+not\s+be\s+(?:provided|offered|supported)\b",
    r"\b(?:visa|immigration)\s+sponsorship\s+(?:is\s+)?unavailable\b",
]
_NEG += [
    r"\b(?:visa|immigration|work permit|employment visa)\s+sponsorship\b[^.;\n]{0,45}\b(?:unavailable|not\s+being\s+offered)\b",
    r"\b(?:cannot|will not|do not|does not|unable to)\s+(?:provide|offer|support|transfer)\s+(?:[a-z-]+\s+){0,4}(?:visa|immigration|h-?1b|work permit)\b",
    r"\b(?:must|required to)\s+(?:be\s+)?(?:currently\s+)?(?:authorized|authorised|eligible)\s+to\s+work\b[^.;\n]{0,100}\bwithout\b[^.;\n]{0,35}\bsponsor",
]
NEG_SPONSOR = re.compile("|".join(_NEG), re.I)
# "sponsor" alone is ambiguous (event sponsorship); require a work-authorisation context in the sentence
CONTEXT = re.compile(r"visa|immigration|h-?1b|work authori[sz]ation|employment|authori[sz]ed|"
                     r"candidate|applicant|work permit|sponsorship", re.I)
EVENT_NOISE = re.compile(r"\b(?:event|conference|sponsored content|brand|marketing)\s+sponsorship", re.I)


def no_sponsorship(text: str) -> str:
    """Return the matching sentence if the JD says sponsorship is not provided, else ''."""
    for sent in re.split(r"(?<=[.!?])\s+|\n+", text or ""):
        m = NEG_SPONSOR.search(sent)
        if m and CONTEXT.search(sent) and not EVENT_NOISE.search(sent) and not sent.rstrip().endswith("?"):
            return sent.strip()
    return ""


# A statement of possibility, eligibility, or a question is not a promise.
POSITIVE_SPONSOR = re.compile(
    r"\b(?:visa|immigration|employment visa|h-?1b)\s+sponsorship\s+(?:is\s+)?(?:available|offered|provided|supported)\b"
    r"|\b(?:we|chewy)\s+(?:offer|provide|support)\s+(?:visa|immigration|employment visa)\s+sponsorship\b"
    r"|\b(?:visa|immigration|employment visa|h-?1b)\s+sponsorship\s*[:–-]\s*(?:yes|available|provided|offered)\b", re.I)
UNCERTAIN_SPONSOR = re.compile(
    r"\b(?:may|might|could|possibly|potentially|whether|if|subject to|case.by.case|not guaranteed|not necessarily|"
    r"not always|not all|depending on|at our discretion|eligibility for|unless|except|only|"
    r"eligible|eligibility|certain|select(?:ed)?|limited|some|where applicable|where permitted|"
    r"when applicable|as applicable|on a discretionary basis|subject to approval|not guaranteed)\b", re.I)

def sponsorship_status(text):
    if no_sponsorship(text):
        return "Not available"
    sentences = re.split(r"(?<=[.!?])\s+|\n+", text or "")
    # An immediately following qualification can narrow an otherwise positive
    # statement. Do not use unrelated compensation/benefits eligibility.
    for index, sentence in enumerate(sentences):
        following = sentences[index + 1] if index + 1 < len(sentences) else ""
        qualification = bool(UNCERTAIN_SPONSOR.search(following) and re.search(
            r"\b(?:sponsorship|visa|immigration|h-?1b|work permit)\b|^\s*(?:this|it)\s+(?:is|may be|will be)\b",
            following, re.I))
        if (POSITIVE_SPONSOR.search(sentence) and not qualification and not UNCERTAIN_SPONSOR.search(sentence)
                and not EVENT_NOISE.search(sentence) and not sentence.rstrip().endswith("?")
                and not re.search(r"\b(?:not|never|no)\b",sentence,re.I)):
            return "Available (stated)"
    return "Not specified"


def confirmed_us(loc):
    """Pilot: require positive US evidence; unknown/remote-only is not enough."""
    for part in (loc or "").split(";"):
        if re.search(r"\bUnited States\b", part, re.I) or US_WORD_CS.search(part) or re.search(r"\b(?:U\.S\.|USA|US)\b", part):
            return True
        if not FOREIGN.search(part) and (US_ABBR.search(part) or US_NAMES.search(part)):
            return True
    return False

