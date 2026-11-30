"""Conservative seniority and minimum-experience eligibility."""
import re

MAX_YEARS = 8
SECURITY_ROLE = re.compile(
    r"\b(?:product|application|app|cloud|infrastructure|platform|information|offensive|defensive|network|software|data|corporate|enterprise|endpoint|mobile|system|systems)\s+security\b"
    r"|\bsecurity\s+(?:engineer(?:ing)?|developer|analyst|specialist|architect|researcher|operations)\b"
    r"|\b(?:cyber[- ]?security|appsec|devsecops|infosec|iam|identity\s+(?:and|&)\s+access\s+management|identity\s+access\s+management)\b"
    r"|\b(?:penetration\s+test(?:er|ing)|red\s+team|blue\s+team|security\s+assurance|security\s+software|security\s+platform)\b"
    r"|\b(?:software\s+engineer|developer)\b[\s,:/()\-–—]+security\b", re.I)
SENIORITY = re.compile(r"\b(?:distinguished|fellow|staff|principal|lead|manager|management|director|head|vp|vice president|chief)\b", re.I)
# Shared by direct ATS, cached indexes, publication and existing-row cleanup.
EXCLUDED_TITLE = re.compile(SENIORITY.pattern+"|"+SECURITY_ROLE.pattern,re.I)
YEARS = re.compile(r"\b(?:(?P<comparison>more than|over|greater than|at least|minimum of)\s+)?(?P<low>\d{1,2})(?:\s*(?:[-–—]|to)\s*(?P<high>\d{1,2}))?\s*\+?\s*(?:years?|yrs?)\b(?P<tail>[^.;\n]{0,100})", re.I)
PREFERRED = re.compile(r"\b(?:preferred(?: qualifications)?|nice[- ]to[- ]have|bonus points?|desired qualifications|good to have)\b", re.I)
REQUIRED = re.compile(r"\b(?:minimum qualifications|required qualifications|basic qualifications|minimum requirements|required experience|what you.ll need)\b", re.I)
CONTEXT = re.compile(r"\b(?:experience|professional|engineering|development|developing|programming|working|building|designing|coding)\b", re.I)
NOISE = re.compile(r"\b(?:ago|old|vesting|vacation|anniversary|warranty|founded)\b", re.I)

def requirements(text):
    """Return evidence of required experience, excluding preferred sections."""
    preferred = False
    for line in re.split(r"\n+|(?<=[.!?])\s+", text or ""):
        if REQUIRED.search(line):
            preferred = False
        if PREFERRED.search(line):
            preferred = True
        if preferred:
            continue
        matches = []
        for m in YEARS.finditer(line):
            if NOISE.search(m.group("tail")) or not CONTEXT.search(line):
                continue
            minimum = int(m.group("low"))
            if (m.group("comparison") or "").lower() in ("more than","over","greater than"):
                minimum += 1
            matches.append((minimum, m.group(0).strip()))
        # Degree/experience alternatives are common; do not reject when a lower path exists.
        if len(matches)>1 and re.search(r"\b(?:or|alternatively)\b",line,re.I):
            yield min(matches,key=lambda v:v[0])
        else:
            yield from matches

def experience_exclusion(text):
    values = list(requirements(text))
    # Across separate qualification lines, possible degree alternatives are ambiguous.
    if values and any(n <= MAX_YEARS for n,_ in values):
        return ""
    return next((e for n,e in values if n > MAX_YEARS), "")

CLEARANCE = re.compile(
    r"\bsecurity\s+clearances?\b|\b(?:secret|top[- ]secret|TS/SCI|TS\s*/\s*SCI|SCI|DOE\s+Q|public trust)\s+clearances?\b"
    r"|\b(?:active|current|valid|required|obtain|maintain|hold|possess|eligible for)\s+(?:an?\s+)?(?:U\.?\s*S\.?\s+)?(?:top[- ]secret|secret|TS/SCI)\b"
    r"|\b(?:TS/SCI|top[- ]secret)\b", re.I)

def clearance_required(text):
    """Conservatively exclude clearance mentions anywhere in the JD."""
    return bool(CLEARANCE.search(text or ""))

def reason(title, description):
    if clearance_required(description):
        return "Security clearance mentioned in job description"
    if SECURITY_ROLE.search(title or ""):
        return "Excluded security-focused role"
    if EXCLUDED_TITLE.search(title or ""):
        return "Excluded seniority"
    evidence = experience_exclusion(description)
    return "Experience exceeds 8 years: " + evidence if evidence else ""

def stored_reason(row):
    # Older rows store snippets without section context; do not infer required vs preferred.
    if SECURITY_ROLE.search(str(row.get("title",""))):
        return "Excluded security-focused role"
    if EXCLUDED_TITLE.search(str(row.get("title",""))):
        return "Excluded seniority"
    return ""
