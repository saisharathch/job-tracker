"""Offline draft permission outreach for the first employer pilot.

Drafts only: no recipient guessing, messaging, permission or registry mutation.
"""
import json
import os
from datetime import datetime, timezone

from scripts.public_employer_pilot import CONFIG, load_pilot, state
from scripts.public_employer_research import RESEARCH, RESEARCH_MAX_AGE, DISCREPANCIES, validate_research
from scripts.public_source_onboarding import candidate_inventory, review_state
from scripts.public_source_review import APPROVALS, safe_cell
from tracker.public_board import load_sources

LIMIT = 5
ORDER = {"exact_board_observed": 0, "provider_indicated": 1, "exact_board_unconfirmed": 2}


def priority_packet(research, pilot, records, approvals, today):
    researched_on, observations = validate_research(research, pilot)
    age = (today - researched_on).days
    queue = []
    for candidate in pilot:
        name = candidate["company"]
        row = observations[name]
        record = records.get(name, {})
        ident = state(record.get("identity_review"), today, True)
        collection = state(record.get("collection_review"), today)
        redistribution = review_state(candidate, approvals, today)
        observation = row["identity_observation"]
        if not 0 <= age <= RESEARCH_MAX_AGE:
            action = "Refresh research before outreach"
        elif observation in DISCREPANCIES or redistribution in (
                "Board conflict — investigate", "Catalog identity mismatch — investigate"):
            action = "Resolve exact source identity first"
        elif ident == collection == "current" and redistribution.startswith("Current"):
            action = "Existing reviews; use publication readiness gates"
        else:
            action = "Prepare permission request"
        queue.append({"candidate": candidate, "observation": row,
                      "identity": ident, "collection": collection, "redistribution": redistribution,
                      "action": action})
    pending = sorted((r for r in queue if r["action"] == "Prepare permission request"),
                     key=lambda r: (ORDER.get(r["observation"]["identity_observation"], 99),
                                    r["candidate"]["company"].casefold()))
    return queue, pending[:LIMIT]


def draft(row):
    candidate = row["candidate"]
    name = safe_cell(candidate["company"])
    # The previously validated public URLs are candidate identities, never
    # interpreted as permission or evidence of actual vacancies.
    board = safe_cell(candidate["careers_url"])
    ref = safe_cell(row["observation"]["employer_reference"])
    prefix = safe_cell(candidate["listing_prefix"])
    return [
        f"### {name} — draft only", "",
        f"Official employer reference: {ref}",
        f"Candidate board: {board}",
        f"Candidate listing prefix: {prefix}",
        "",
        f"Subject: Permission to link to and display selected {name} job information",
        "",
        f"Hello {name} recruiting or careers team,",
        "",
        "I am developing Public Job Tracker, a free job discovery website that sends applicants "
        "directly to employers' official application pages. Could you confirm the current official "
        "job-board source or approved feed for your company?",
        "",
        "May we perform two separately scoped activities:",
        "",
        "1. Retrieve a bounded sample from an approved public feed solely to evaluate source identity, "
        "data quality and freshness, without publishing that sample.",
        "2. If separately authorized, periodically retrieve and display only permitted job metadata "
        "(title, location, original posting date, employment type, employer-stated compensation "
        "and visa sponsorship wording where expressly available), plus the official application link.",
        "",
        "Please specify the allowed fields, collection method, request rate, attribution, "
        "redistribution scope, review/expiry date, and corrections or takedown process. "
        "We will not infer sponsorship, copy full job descriptions, or accept applications on your behalf. "
        "If either activity is not permitted, please tell us; we will withhold it.",
        "",
        "Thank you, Public Job Tracker team", "",
    ]


def markdown(research, pilot, records, approvals, today):
    queue, selected = priority_packet(research, pilot, records, approvals, today)
    names = {r["candidate"]["company"] for r in selected}
    lines = ["## First employer permission outreach", "",
             f"Drafts selected: {len(selected)} of {len(queue)} candidates. No messages sent.",
             "Order is based on recorded identity observations, not hiring activity or permission.", "",
             "| Employer | Recorded observation | Next action |",
             "| --- | --- | --- |"]
    for row in queue:
        name = row["candidate"]["company"]
        action = "Draft below (review before sending)" if name in names else row["action"]
        lines.append("| " + " | ".join(safe_cell(str(v)) for v in (
            name, row["observation"]["identity_observation"], action)) + " |")
    lines.extend(["", "Use the official employer reference to locate an appropriate recruiting/legal contact. "
                  "No contact address is assumed. Do not put private emails or confidential correspondence in the public repository.",
                  "Only genuine, independently reviewed public evidence can satisfy existing source gates.", ""])
    for row in selected:
        lines.extend(draft(row))
    return "\n".join(lines) + "\n"


def main():
    pilot, records = load_pilot(json.loads(CONFIG.read_text()), candidate_inventory())
    approvals = load_sources(json.loads(APPROVALS.read_text()), allow_empty=True)
    result = markdown(json.loads(RESEARCH.read_text()), pilot, records, approvals,
                      datetime.now(timezone.utc).date())
    if path := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as output:
            output.write(result)
    print(result, flush=True)


if __name__ == "__main__":
    main()
