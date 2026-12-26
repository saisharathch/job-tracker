"""Fail-closed collection checkpoint; a partial Sheets snapshot is not complete coverage."""
import os

# Observed 2026-12-16: https://www.upgrade.com/careers/ links to
# https://jobs.ashbyhq.com/upgrade. Do not automatically change job-key namespaces.
UPGRADE_REVIEW = "Legacy Greenhouse board withheld: employer links to Ashby; reconcile source and existing requisitions"


def source_hold(company, ats, token):
    if ((company or "").strip().casefold(), ats, (token or "").casefold()) == ("upgrade", "greenhouse", "upgrade"):
        return UPGRADE_REVIEW
    if ((company or "").strip().casefold(), ats, (token or "").casefold()) == ("coursera", "greenhouse", "coursera"):
        return "Legacy Greenhouse source withheld: official careers portal changed; replacement adapter unverified"
    return None


def collection_state(errors, observed, complete):
    """Only actual observations can establish a usable snapshot.

    Require at least one complete board with observed requisitions for a
    partial mirror. Indexed placeholders and empty/failed boards don't count.
    """
    observed = set(observed)
    if not observed:
        return "failed"
    if not errors:
        return "complete"
    return "partial" if observed.intersection(complete) else "failed"


def finish_collection(errors, observed, complete, *, defer_partial=False):
    """Call only after all Sheets writes, audit, checkpoints and log succeed.

    Normal CLI runs fail on source errors. The workflow may explicitly defer
    only a recorded partial outcome until its mandatory final failure step.
    Unexpected failures and missing output paths cannot be deferred.
    """
    state = collection_state(errors, observed, complete)
    path = os.getenv("GITHUB_OUTPUT")
    if state != "failed" and path:
        with open(path, "a", encoding="utf-8") as output:
            output.write(f"snapshot_state={state}\n")
    print(f"Collection snapshot: {state}; complete observed boards: "
          f"{len(set(observed).intersection(complete))}; source errors: {len(errors)}", flush=True)
    if state != "complete" and not (state == "partial" and defer_partial and path):
        raise RuntimeError("Collection degraded or no usable observations; check Run log")
    return state
