"""Conservative JD enrichment; no external AI or resume uploads."""
import re
import os

def experience(text):
    pattern = r"\b(\d{1,2}(?:\s*[-–]\s*\d{1,2})?\s*\+?)\s*(?:years|yrs)\b[^.\n;]{0,90}"
    return "; ".join(dict.fromkeys(m.group(0).strip() for m in re.finditer(pattern, text or "", re.I)))[:800]

def resume_match(stack):
    skills = {s.strip().casefold() for s in os.getenv("RESUME_SKILLS", "").split(",") if s.strip()}
    required = {s.strip().casefold() for s in (stack or "").split(",") if s.strip()}
    if not skills or not required:
        return "", ""
    return round(100 * len(skills & required) / len(required)), ", ".join(sorted(required - skills))
