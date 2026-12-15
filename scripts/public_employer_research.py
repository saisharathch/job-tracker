"""Offline research handoff; observations never become source approvals."""
from datetime import date, datetime, timezone
import argparse
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

from scripts.public_employer_pilot import CONFIG, load_pilot, state
from scripts.public_source_onboarding import candidate_inventory, identity, review_state, select_batch
from scripts.public_source_review import APPROVALS, safe_cell
from tracker.public_board import load_sources, safe_url, clean

RESEARCH = Path(__file__).resolve().parents[1] / "docs/public-employer-research.json"
OBSERVATIONS = {
    "board_case_difference", "alternate_provider_observed", "board_redirect_observed",
    "provider_indicated", "exact_board_unconfirmed", "exact_board_observed",
}
DISCREPANCIES = {"board_case_difference", "alternate_provider_observed", "board_redirect_observed"}
# Advisory research refresh interval, distinct from operator permission review deadlines.
RESEARCH_MAX_AGE = 90


def public_ref(value):
    # Research may cite a public URL with a query (e.g. an employer's application link).
    # Do not accept credentials, private addresses, fragments, or arbitrary query parameters.
    if not isinstance(value, str) or len(value) > 1000:
        return False
    try:
        u = urlsplit(value)
        return bool(safe_url(u._replace(query="").geturl())
                    and (not u.query or (u.hostname == "www.carvana.com"
                                         and u.path == "/careers/apply"
                                         and u.query.startswith("gh_jid=")
                                         and u.query[7:].isascii() and u.query[7:].isdigit())))
    except ValueError:
        return False


def note(value):
    if not isinstance(value, str) or not clean(value, 1000):
        raise ValueError("Invalid research note")


def validate_research(config, pilot):
    if (not isinstance(config, dict) or set(config) != {"version", "researched_on", "providers", "employers"}
            or type(config["version"]) is not int or config["version"] != 1
            or not isinstance(config["providers"], dict)
            or set(config["providers"]) != {c["source"] for c in pilot}
            or not isinstance(config["employers"], list)):
        raise ValueError("Invalid research schema")
    day = date.fromisoformat(config["researched_on"])
    if day.isoformat() != config["researched_on"]:
        raise ValueError("Use ISO research date")
    for provider in config["providers"].values():
        if (not isinstance(provider, dict) or set(provider) != {"documentation", "terms_reference", "finding"}
                or not public_ref(provider["documentation"]) or not public_ref(provider["terms_reference"])):
            raise ValueError("Invalid provider research")
        note(provider["finding"])
    expected = {c["company"]: identity(c) for c in pilot}
    rows = {}
    for row in config["employers"]:
        if not isinstance(row, dict) or set(row) != {
                "company", "source", "listing_prefix", "careers_url", "employer_reference",
                "terms_reference", "additional_references", "identity_observation", "observed_board",
                "identity_note", "terms_note"}:
            raise ValueError("Research cannot carry approval fields")
        name = row["company"]
        if not isinstance(name, str) or name in rows or expected.get(name) != identity(row):
            raise ValueError("Research identity differs from the current catalog; review required")
        if not public_ref(row["employer_reference"]) or not public_ref(row["terms_reference"]):
            raise ValueError("Invalid employer reference")
        refs = row["additional_references"]
        if not isinstance(refs, list) or len(refs) > 5 or not all(public_ref(r) for r in refs):
            raise ValueError("Invalid additional reference")
        observation = row["identity_observation"]
        board = row["observed_board"]
        if observation not in OBSERVATIONS or (board is not None and not public_ref(board)):
            raise ValueError("Invalid board observation")
        if observation in DISCREPANCIES | {"exact_board_observed"} and not board:
            raise ValueError("Board observation requires a reference")
        if observation == "exact_board_observed" and board.rstrip("/") != row["careers_url"].rstrip("/"):
            raise ValueError("Exact observed board must match catalog")
        for key in ("identity_note", "terms_note"):
            note(row[key])
        rows[name] = row
    if set(rows) != set(expected):
        raise ValueError("Research must cover every pilot employer")
    return day, rows


def report(config, pilot, records, approvals, today, batch):
    researched_on, rows = validate_research(config, pilot)
    age = (today - researched_on).days
    freshness = "future" if age < 0 else "refresh_due" if age > RESEARCH_MAX_AGE else "recent"
    selected = select_batch(pilot, batch)
    lines = ["## Employer research and permission handoff", "",
             f"Research date: {researched_on}; status: **{freshness}**; batch {batch}.",
             "Observations are not grants, attestations, or publication approvals.",
             "Collection and redistribution require separate current operator reviews.", "",
             "| Employer | Identity observation | Pilot identity | Collection review | Redistribution review | Next action |",
             "| --- | --- | --- | --- | --- | --- |"]
    for candidate in selected:
        name = candidate["company"]
        row = rows[name]
        record = records.get(name, {})
        ident = state(record.get("identity_review"), today, True)
        collection = state(record.get("collection_review"), today)
        redistribution = review_state(candidate, approvals, today)
        next_action = ("Reconcile exact board before review" if row["identity_observation"] in DISCREPANCIES
                       else "Confirm exact board and obtain scoped permission")
        if freshness != "recent":
            next_action = "Refresh research; " + next_action
        lines.append("| " + " | ".join(safe_cell(str(v)) for v in (
            name, row["identity_observation"], ident, collection, redistribution, next_action)) + " |")
    lines += ["", "See docs/public-employer-research.json for official references and observations.",
              "No API calls, approvals, permission requests or publication performed by this report.",
              "Separate Phase 94 gates remain authoritative; research does not replace them."]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--batch", type=int, default=1)
    args = parser.parse_args()
    try:
        pilot, records = load_pilot(json.loads(CONFIG.read_text()), candidate_inventory())
        approvals = load_sources(json.loads(APPROVALS.read_text()), allow_empty=True)
        result = report(json.loads(RESEARCH.read_text()), pilot, records, approvals,
                        datetime.now(timezone.utc).date(), args.batch)
        if path := os.environ.get("GITHUB_STEP_SUMMARY"):
            with open(path, "a", encoding="utf-8") as out:
                out.write(result)
        print(result, flush=True)
    except (OSError, ValueError, TypeError, KeyError):
        parser.exit(1, "Research handoff failed: check schema, catalog drift, dates and batch.\n")


if __name__ == "__main__":
    main()
