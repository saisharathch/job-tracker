"""Conservative JD enrichment; no external AI or resume uploads."""
import re
import os
from .skills import tokens, skill_match

def experience(text):
    pattern = r"\b(\d{1,2}(?:\s*[-–]\s*\d{1,2})?\s*\+?)\s*(?:years|yrs)\b[^.\n;]{0,90}"
    return "; ".join(dict.fromkeys(m.group(0).strip() for m in re.finditer(pattern, text or "", re.I)))[:800]

def resume_match(stack):
    score, _, missing = skill_match(stack, tokens(os.getenv("RESUME_SKILLS", "")))
    return (score if score is not None else ""), ", ".join(sorted(missing))
