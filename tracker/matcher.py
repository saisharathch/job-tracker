"""Title + job-description matching. Pure functions, no network."""
import re
from . import config


def _t(cat, w, pat, flags=re.I):
    return (cat, w, re.compile(pat, flags))


# Tech dictionary: name -> (category, weight, regex). weight 2 = strong, 1 = weak.
TECH = {
    # Frontend
    "React":      _t("frontend", 2, r"\bReact(?:\.?(?:js|JS))?\b|\breact\.?js\b", 0),  # case-sensitive: avoids the verb "react"
    "Angular":    _t("frontend", 2, r"\bangular(?:js)?\b"),
    "Vue":        _t("frontend", 2, r"\bvue(?:\.?js)?\b"),
    "Next.js":    _t("frontend", 2, r"\bnext\.?js\b"),
    "Svelte":     _t("frontend", 2, r"\bsvelte(?:kit)?\b"),
    "Redux":      _t("frontend", 1, r"\bredux\b"),
    "HTML/CSS":   _t("frontend", 1, r"\b(?:html5?|css3?|sass|scss|tailwind(?:\s?css)?)\b"),
    # Shared
    "TypeScript": _t("shared", 1, r"\btypescript\b"),
    "JavaScript": _t("shared", 1, r"\bjavascript\b"),
    # Backend (strong)
    "Node.js":    _t("backend", 2, r"\bnode\.?js\b"),
    "Express":    _t("backend", 2, r"\bexpress\.?js\b"),
    "NestJS":     _t("backend", 2, r"\bnest\.?js\b"),
    "Python":     _t("backend", 2, r"\bpython\b"),
    "Django":     _t("backend", 2, r"\bdjango\b"),
    "Flask":      _t("backend", 2, r"\bflask\b"),
    "FastAPI":    _t("backend", 2, r"\bfastapi\b"),
    "Java":       _t("backend", 2, r"\bjava\b(?!\s*script)"),
    "Spring":     _t("backend", 2, r"\bspring\s*boot\b|\bspring\s+framework\b"),
    "Kotlin":     _t("backend", 2, r"\bkotlin\b"),
    "Go":         _t("backend", 2,
                     r"\b[Gg]olang\b|\bGo\s+(?:programming|language)\b"
                     r"|\b(?:Python|Java|Node(?:\.js)?|Ruby|Rust|C\+\+)\s*[,/]\s*Go\b"
                     r"|\bGo\s*[,/]\s*(?:Python|Java|Rust|Node|Ruby|C\+\+)\b", 0),
    ".NET/C#":    _t("backend", 2, r"(?<!\w)c#|(?<!\w)\.net\b|\basp\.net\b"),
    "Ruby/Rails": _t("backend", 2, r"\bruby\b|\brails\b"),
    "PHP":        _t("backend", 2, r"\bphp\b|\blaravel\b"),
    "Rust":       _t("backend", 2, r"\bRust\b", 0),
    # Backend (weak)
    "SQL/DB":     _t("backend", 1, r"\b(?:sql|postgres(?:ql)?|mysql|mongodb|redis)\b"),
    "APIs":       _t("backend", 1, r"\b(?:rest(?:ful)?\s+apis?|graphql|grpc|microservices?)\b"),
}

# Text after one of these headings counts at half weight
NICE_TO_HAVE = re.compile(
    r"nice[- ]to[- ]have|bonus points?|preferred qualifications|good to have|"
    r"extra credit|bonus:", re.I)
REQUIRED_HEADING = re.compile(r"(?:minimum|required|basic)\s+(?:qualifications|requirements|skills|experience)\s*:?", re.I)
SECTION = re.compile(r"(?P<preferred>"+NICE_TO_HAVE.pattern+r")|^[\t ]*(?:[-•][\t ]*)?(?P<required>"+REQUIRED_HEADING.pattern+r")", re.I | re.M)

_PREFIX = (r"software|application|web|front[- ]?end|back[- ]?end|full[- ]?stack|platform|api|ui|"
           r"integration|cloud|react|angular|vue|node(?:\.?js)?|java|javascript|typescript|python|"
           r"golang|ruby|php|\.net|dotnet|mobile|systems?")
TITLE_INCLUDE = re.compile(
    rf"\b(?:{_PREFIX})\b[\w\s,./&()+#-]*?\b(?:engineer|developer|architect)\b"
    r"|\b(?:programmer|member of technical staff|sde|swe|sdet)\b"
    r"|^(?:\W*(?:senior|sr|junior|jr|lead|staff|principal|associate)\b)*\W*developer\b"
    r"(?!\s+(?:advocate|relations|experience|evangelist))",
    re.I)

TITLE_EXCLUDE = re.compile(
    r"\b(?:recruiter|recruiting|sales|marketing|account (?:executive|manager)|customer success|"
    r"hr|finance|legal|designer|data analyst|content|support specialist)\b", re.I)

SALARY_RE = re.compile(
    r"[$€£]\s?\d{2,3}(?:,\d{3}|k|K)\s*(?:-|–|—|to)\s*[$€£]?\s?\d{2,3}(?:,\d{3}|k|K)")


def match_jd(text: str) -> dict:
    """Score a job description against the tech dictionary."""
    text = text or ""
    # Section headings can alternate. Do not treat later required skills as
    # optional just because a preferred section appeared earlier.
    required_parts, nice_parts = [], []
    preferred = False
    start = 0
    for heading in SECTION.finditer(text):
        (nice_parts if preferred else required_parts).append(text[start:heading.start()])
        preferred = bool(heading.group("preferred"))
        start = heading.end()
    (nice_parts if preferred else required_parts).append(text[start:])
    required, nice = "\n".join(required_parts), "\n".join(nice_parts)
    hits, score, strong, cats = [], 0.0, 0, set()
    for name, (cat, w, pat) in TECH.items():
        if pat.search(required):
            hits.append(name); score += w
            strong += w >= 2
            if cat != "shared": cats.add(cat)
        elif nice and pat.search(nice):
            hits.append(name + "*"); score += w * 0.5      # * = only in nice-to-have
    return {"score": score, "strong": strong, "hits": hits, "cats": cats}


def seniority(title: str) -> str:
    t = title.lower()
    for label, pat in [("Intern", r"\bintern(?:ship)?\b"), ("Principal", r"\bprincipal\b"),
                       ("Staff", r"\bstaff\b"), ("Lead", r"\blead\b|\bmanager\b"),
                       ("Senior", r"\bsenior\b|\bsr\b\.?|\b(?:iii|iv)\b|\bl[56]\b"),
                       ("Junior", r"\bjunior\b|\bjr\b\.?|\bentry\b|\bassociate\b|\bnew grad\b")]:
        if re.search(pat, t):
            return label
    return "Mid"


def role_type(title: str, cats: set) -> str:
    t = title.lower()
    if re.search(r"full[- ]?stack", t): return "Full-stack"
    if re.search(r"front[- ]?end|\bui\b", t): return "Frontend"
    if re.search(r"back[- ]?end|\bapi\b|server[- ]side", t): return "Backend"
    if cats == {"frontend", "backend"}: return "Full-stack"
    if cats == {"frontend"}: return "Frontend"
    if cats == {"backend"}: return "Backend"
    return ""


def classify(title: str, jd_text: str) -> dict | None:
    """Return match info (with tier 1/2/3) or None if the job should be dropped."""
    jd = match_jd(jd_text)
    title_ok = bool(TITLE_INCLUDE.search(title))
    if title_ok:
        tier = 1 if jd["score"] >= config.MIN_SCORE else 2
    elif (jd["score"] >= config.MIN_SCORE
          and (jd["strong"] >= 1 or not config.TIER3_NEEDS_STRONG)
          and not TITLE_EXCLUDE.search(title)):
        tier = 3
    else:
        return None
    return {
        "match_tier": tier,
        "match_score": round(jd["score"], 1),
        "tech_stack": ", ".join(h for h in jd["hits"] if not h.endswith("*")),
        "match_reason": ("title" if title_ok else "JD") + ": " + ", ".join(jd["hits"]),
        "role_type": role_type(title, jd["cats"]),
        "seniority": seniority(title),
    }


def find_salary(text: str) -> str:
    m = SALARY_RE.search(text or "")
    return m.group(0) if m else ""
