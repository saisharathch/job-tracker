"""Offline, operator-only preparation of a bounded employer approval pilot.

The checked-in catalog gives candidate board identities, not approval or live
registry evidence. This module never reads Sheets, requests an employer site,
writes the production allowlist, or publishes job data.
"""
import argparse
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path

from scripts.public_source_review import APPROVALS, load_directory, name_key, safe_cell
from tracker import catalog
from tracker.public_board import load_sources, prefix_board, review_dates, review_current, safe_url

BATCH_SIZE = 5
RENEWAL_DAYS = 30


def candidate_inventory(entries=None, catalog_rows=None):
    entries = load_directory() if entries is None else entries
    catalog_rows = catalog.rows() if catalog_rows is None else catalog_rows
    by_name, boards = {}, set()
    directory = {name_key(e["name"]): e for e in entries}
    for company, url, source, token, *_ in catalog_rows:
        key = name_key(company)
        if key not in directory or source not in catalog.BASE or not token:
            continue
        prefix = url.rstrip("/") + ("/jobs/" if source == "greenhouse" else "/")
        if prefix_board(source, prefix) != token:
            continue
        board = (source, token.casefold())
        if key in by_name or board in boards:
            raise ValueError("Ambiguous public candidate employer or ATS board")
        if not safe_url(directory[key]["url"]):
            continue
        boards.add(board)
        by_name[key] = {"company": company, "source": source, "listing_prefix": prefix,
                        "careers_url": directory[key]["url"], "category": directory[key]["category"]}
    # Alphabetical batches are deterministic, not a claim of permission or hiring.
    return sorted(by_name.values(), key=lambda e: e["company"].casefold())


def candidate_batches(candidates):
    return [candidates[i:i + BATCH_SIZE] for i in range(0, len(candidates), BATCH_SIZE)]


def select_batch(candidates, number):
    batches = candidate_batches(candidates)
    if type(number) is not int or not 1 <= number <= len(batches):
        raise ValueError("Choose an existing 1-based employer review batch")
    return batches[number - 1]


def identity(entry):
    return {key: entry[key] for key in ("company", "source", "listing_prefix", "careers_url")}


def review_state(candidate, approvals, today):
    matches = [entry for name, entry in approvals.items()
               if name_key(name) == name_key(candidate["company"])]
    if not matches:
        # A board already assigned to another name is a conflict, not a new candidate.
        board = prefix_board(candidate["source"], candidate["listing_prefix"])
        if any(entry["source"] == candidate["source"] and
               prefix_board(entry["source"], entry["listing_prefix"]).casefold() == board.casefold()
               for entry in approvals.values()):
            return "Board conflict — investigate"
        return "Permission review required"
    if len(matches) != 1 or identity(matches[0]) != identity(candidate):
        return "Catalog identity mismatch — investigate"
    review = matches[0]["review"]
    start, deadline = review_dates(review)
    if today < start:
        return "Future review — withheld"
    if today > deadline:
        return "Expired review — renew"
    if deadline - today <= timedelta(days=RENEWAL_DAYS):
        return "Current review — renewal due soon"
    return "Current recorded review"


def draft_batch(candidates, approvals, today, number):
    # Only new candidates; never overwrite existing reviews or fill invented evidence.
    return {"sources": [
        dict(identity(candidate), review={"basis": "", "reference": "",
                                         "reviewed_on": "", "review_by": ""})
        for candidate in select_batch(candidates, number)
        if review_state(candidate, approvals, today) == "Permission review required"
    ]}


def validate_proposal(proposal, approvals, candidates, today):
    """Validate new pilot additions only; no state changes or permission determination."""
    proposed = load_sources(proposal)
    if len(proposed) > BATCH_SIZE:
        raise ValueError("Review at most five new employers per pilot proposal")
    by_name = {candidate["company"]: candidate for candidate in candidates}
    existing_names = {name_key(name) for name in approvals}
    for name, entry in proposed.items():
        candidate = by_name.get(name)
        if not candidate or identity(candidate) != identity(entry):
            raise ValueError("Proposal does not match the exact current catalog identity")
        if name_key(name) in existing_names or review_state(candidate, approvals, today) != "Permission review required":
            raise ValueError("Proposal duplicates or conflicts with an existing review")
        if not review_current(entry["review"], today):
            raise ValueError("Proposal requires a current recorded review")
    # Apply the original allowlist's duplicate employer/board checks to the combined set.
    load_sources({"sources": list(approvals.values()) + list(proposed.values())})
    return len(proposed)


def summary(candidates, approvals, today, number):
    batch = select_batch(candidates, number)
    states = [review_state(candidate, approvals, today) for candidate in candidates]
    pending = states.count("Permission review required")
    current = sum(state.startswith("Current") for state in states)
    lines = [
        "## Public employer onboarding queue",
        "",
        f"Native candidates: **{len(candidates)}**; permission review required: **{pending}**; "
        f"current matching recorded reviews: **{current}**; "
        f"renewal due within {RENEWAL_DAYS} days: **{states.count('Current review — renewal due soon')}**.",
        "",
        "Registry enablement, complete collection evidence, vacancies and redistribution rights "
        "are not established by this report. No employer was approved, enabled or published.",
        "",
        f"### Review batch {number}/{len(candidate_batches(candidates))} (alphabetical, up to {BATCH_SIZE} employers)",
        "",
        "| Company | Industry | Adapter | Candidate career page | State |",
        "| --- | --- | --- | --- | --- |",
    ]
    for candidate in batch:
        row = [candidate["company"], candidate["category"], candidate["source"],
               candidate["careers_url"], review_state(candidate, approvals, today)]
        lines.append("| " + " | ".join(safe_cell(value) for value in row) + " |")
    lines += ["", "Review the employer-specific rights evidence and exact enabled collector board. "
              "The optional draft has blank evidence fields, is intentionally invalid until completed, "
              "and is not a production allowlist. Keep listing publication disabled until review and collection gates pass."]
    return "\n".join(lines) + "\n"


def write_draft(path, data):
    # A draft may be written only to a new file, never the committed approval config.
    if path.resolve() == APPROVALS.resolve():
        raise ValueError("Refusing to write to the production approval file")
    with path.open("x", encoding="utf-8") as output:
        json.dump(data, output, ensure_ascii=True, indent=2)
        output.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=int, default=1, help="Stable 1-based review batch")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--draft", type=Path, help="Write NEW incomplete proposal JSON file")
    mode.add_argument("--proposal", type=Path, help="Validate a completed new-source proposal, without writing")
    args = parser.parse_args()
    try:
        today = datetime.now(timezone.utc).date()
        approvals = load_sources(json.loads(APPROVALS.read_text(encoding="utf-8")), allow_empty=True)
        candidates = candidate_inventory()
        if args.proposal:
            count = validate_proposal(json.loads(args.proposal.read_text(encoding="utf-8")),
                                      approvals, candidates, today)
            report = (f"Validated {count} proposed source(s) against catalog and existing reviews. "
                      "No source was approved or published; confirm permission and collection evidence separately.\n")
        else:
            report = summary(candidates, approvals, today, args.batch)
            if args.draft:
                write_draft(args.draft, draft_batch(candidates, approvals, today, args.batch))
    except (OSError, ValueError, TypeError, KeyError):
        # Do not print file contents, arbitrary input values, or review references.
        parser.exit(1, "Onboarding check failed: verify batch, catalog identity, proposal evidence dates, "
                       "duplicates and output path (draft must be new).\n")
    import os
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as output:
            output.write(report)
    print(report, flush=True)


if __name__ == "__main__":
    main()
