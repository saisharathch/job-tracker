"""Conservative employer-provided compensation and employment evidence."""
import re
from decimal import Decimal, InvalidOperation

_TYPES = {
    "fulltime": "full-time", "parttime": "part-time",
    "contract": "contract", "contractor": "contract", "temporary": "contract",
    "temp": "contract", "intern": "internship", "internship": "internship",
    "perdiem": "contract", "fixedterm": "contract",
}

def normalize_employment(value):
    if isinstance(value, dict):
        value = value.get("name") or value.get("id")
    if isinstance(value, (list, tuple)):
        labels = [normalize_employment(item) for item in value]
        return labels[0] if labels and labels[0] and all(x == labels[0] for x in labels) else ""
    return _TYPES.get(re.sub(r"[\s_-]+", "", str(value or "").casefold()), "")

_LABEL = re.compile(r"(?im)^\s*(?:employment(?:\s+type)?|job\s+type|position\s+type|time\s+type|work\s+type|schedule)\s*:\s*([^\n;]{1,60})")
_TITLE = re.compile(r"(?:\(|\[|\s[-–—]\s)(full[ -]time|part[ -]time|contract|contractor|temporary|internship|intern)(?:[)\]]|$)", re.I)

def employment_type(metadata=None, description="", title=""):
    """Prefer explicit structured or labeled evidence; never infer from benefits."""
    if metadata:
        return normalize_employment(metadata)
    matches = [normalize_employment(m.group(1).strip().rstrip(".")) for m in _LABEL.finditer(description or "")]
    if matches:
        return matches[0] if matches[0] and all(x == matches[0] for x in matches) else ""
    match = _TITLE.search(title or "")
    if match:
        return normalize_employment(match.group(1))
    return "internship" if re.search(r"\b(?:intern|internship)$", (title or "").strip(), re.I) else ""

_NUM = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?[kK]?"
_CUR = r"(?:USD\s*\$?|US\$|\$)"
_PERIOD = r"(?:(?:/|per\s+|a\s+)?\s*(?:year(?:ly)?|annual(?:ly)?|annum|yr|hour(?:ly)?|hr))"
_PAY = re.compile(rf"(?<![\w$]){_CUR}\s*{_NUM}(?:\s*(?:[-–—]|\bto\b)\s*(?:{_CUR}\s*)?{_NUM})?(?:\s*{_PERIOD})?(?![\w]|\.\d|,\d)", re.I)
_CONTEXT = re.compile(r"\b(?:base\s+(?:pay|salary|compensation)|salary|pay\s+(?:range|rate)|hourly\s+(?:pay|rate|wage)|annual\s+(?:pay|compensation)|compensation\s+range)\b", re.I)
_EXCLUDED = re.compile(r"\b(?:bonus|equity|stock|sign[- ]on|relocation|stipend|commission|total compensation|OTE|on[- ]target|up to|at least|starting at|from|minimum|maximum|CAD|AUD|NZD|HKD|SGD|C\$|A\$)\b", re.I)

def find_salary(text):
    """Return only an unambiguous advertised base-pay amount/range.
    Preserve the employer's explicit period, or leave it unspecified.
    Multiple different ranges and non-base-pay/one-sided clauses are not guessed.
    """
    candidates = set()
    for line in (text or "").splitlines():
        for m in _PAY.finditer(line):
            before = line[max(0, m.start()-100):m.start()]
            after = line[m.end():m.end()+45]
            raw = m.group().strip()
            # Do not turn foreign-dollar prefixes, mismatched currencies, /month,
            # or partial decimal numbers into eligible USD numeric ranges.
            if re.search(r"(?i)(?:CAD|AUD|NZD|HKD|SGD|C|A)\s*$", before) or re.match(r"\s*(?:/|per\s+)\s*(?:month|week|day)", after, re.I):
                continue
            if _EXCLUDED.search(before.split(";")[-1]) or re.match(r"\s*(?:[-–—]|to\b|[€£]|\+|bonus\b|in\s+(?:bonus|equity))", after, re.I):
                continue
            if not (_CONTEXT.search(before) or re.search(_PERIOD + r"$", raw, re.I)):
                # Preserve support for simple standalone currency ranges, but not
                # unrelated currency amounts in benefit/financial prose.
                if line.strip() != raw or not re.search(r"[-–—]|\bto\b", raw, re.I):
                    continue
            if not re.search(_PERIOD + r"$", raw, re.I):
                if re.search(r"\b(?:annual|yearly)\s+(?:base\s+)?(?:salary|pay|compensation)\b", before, re.I):
                    raw += "/year"
                elif re.search(r"\bhourly\s+(?:base\s+)?(?:pay|rate|wage|salary)\b", before, re.I):
                    raw += "/hour"
            candidates.add(raw)
    return next(iter(candidates)) if len(candidates) == 1 else ""

def structured_salary(base):
    """Format only explicit structured amounts; don't default currency or round cents."""
    if not isinstance(base, dict):
        return ""
    value = base.get("value")
    if not isinstance(value, dict):
        return ""
    currency = str(base.get("currency") or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", currency):
        return ""
    unit = str(value.get("unitText") or "").strip().lower()
    def amount(v):
        try:
            x = Decimal(str(v))
            if not x.is_finite() or not 0 < x <= 10000000 or x != x.quantize(Decimal(".01")):
                return ""
            return ("$" if currency == "USD" else currency+" ") + format(x, ",.2f").removesuffix(".00")
        except (InvalidOperation, ValueError):
            return ""
    lo, hi, single = (amount(value.get(k)) for k in ("minValue","maxValue","value"))
    if any(value.get(k) is not None and not v for k,v in zip(("minValue","maxValue","value"),(lo,hi,single))):
        return ""
    if lo and hi:
        if Decimal(str(value["minValue"])) > Decimal(str(value["maxValue"])):
            return ""
        result = f"{lo}-{hi}"
    elif lo or hi:
        result = ("From "+lo) if lo else ("Up to "+hi)
    else:
        result = single
    return result + ("/"+unit if result and unit else "")
