"""Conservative read-only interpretation of already collected pay evidence.

No currency conversion, annualization, or salary inference from title/location.
Only simple USD/$ amounts or ranges are numeric. The original text is retained.
"""
import re
from decimal import Decimal, InvalidOperation

_MAX = Decimal("10000000")
_AMOUNT = r"(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d{1,2})?\s*[kK]?"
_CURRENCY = r"(?:US\$|USD\s*\$?|\$)"
_PAY = re.compile(
    rf"\s*{_CURRENCY}\s*(?P<lo>{_AMOUNT})"
    rf"(?:\s*(?:[-–—]|\bto\b)\s*(?:{_CURRENCY}\s*)?(?P<hi>{_AMOUNT}))?"
    r"\s*(?P<period>(?:/|per\s+|a\s+)?\s*(?:year(?:ly)?|annual(?:ly)?|annum|yr|hour(?:ly)?|hr))?\s*",
    re.I,
)

def _amount(value):
    try:
        value = value.strip().replace(",", "").lower()
        amount = Decimal(value[:-1].strip()) * 1000 if value.endswith("k") else Decimal(value)
        return amount if 0 < amount <= _MAX else None
    except (InvalidOperation, ValueError):
        return None

def parse_salary(value):
    """Return (low, high, pay period), or None for unrecognized evidence.

    A single amount is treated as a displayed amount, not a guaranteed offer.
    A bare dollar sign is used as listed in the US-job feed; no FX conversion.
    An unspecified period is never silently converted to annual.
    """
    if not isinstance(value, str) or not value or len(value) > 200:
        return None
    match = _PAY.fullmatch(value)
    if not match:
        return None
    low = _amount(match["lo"])
    high = _amount(match["hi"]) if match["hi"] else low
    if low is None or high is None or low > high:
        return None
    raw = (match["period"] or "").lower().strip()
    period = "hourly" if re.search(r"(?:hour|hr)", raw) else "annual" if raw else "unspecified"
    return low, high, period

def salary_overlaps(parsed, period, minimum=None, maximum=None):
    """Match intersecting advertised intervals within a single pay period."""
    if not period:
        return minimum is None and maximum is None
    if parsed is None or parsed[2] != period:
        return False
    low, high, _ = parsed
    return (minimum is None or high >= minimum) and (maximum is None or low <= maximum)
