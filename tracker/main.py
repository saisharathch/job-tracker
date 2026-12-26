"""Entry point. Usage:
    python -m tracker.main                      # everything
    python -m tracker.main --only ats           # Companies tab: ATS boards + custom career pages
    python -m tracker.main --only aggregators   # Indeed + Hiring.cafe via Apify
    python -m tracker.main --preview greenhouse:stripe   # no Sheets, just print matches
"""
import argparse
import os
import time
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from . import aggregators, config, custom, filters, matcher, sheet, chewy, enrich
from .adapters import ADAPTERS, detect_ats, fetch_jobs
from .board_integrity import complete_board
from .collection_outcome import source_hold, finish_collection
from .source_migration import migrate, replacement, failure_message, migration_conflict
from .source_health import classify, render_alerts, SourceDrift
from . import posting_dates
from .compensation import employment_type
from .listing_urls import walmart_verified


def to_row(job, match):
    score, missing = enrich.resume_match(match['tech_stack'])
    return {
        "experience_required": enrich.experience(job.description),
        "resume_skill_match_pct": score, "missing_resume_skills": missing,
        "job_key": job.key, "company": job.company, "title": job.title,
        "role_type": match["role_type"], "seniority": match["seniority"],
        "tech_stack": match["tech_stack"], "match_tier": match["match_tier"],
        "match_score": match["match_score"], "match_reason": match["match_reason"],
        "location": job.location, "remote": "Yes" if job.remote else "",
        "salary": job.salary, "employment_type": employment_type(job.employment_type, job.description, job.title) or "unknown", "posted_date": job.posted, "job_url": job.url,
        "source": job.ats, "sponsorship": filters.sponsorship_status(job.description),
    }


def match_all(jobs, rejected=None, audit=None):
    """Match exact requisition identities once and retain the best evidence.

    Different official IDs never collapse just because title/location match.
    Explicit exclusion evidence from any copy wins over incomplete copies.
    """
    from .eligibility import reason
    out, quality, dates, blocked = {}, {}, {}, {}
    official_urls = {}
    non_us, no_sponsor = set(), set()
    seen = set()
    today = datetime.now(timezone.utc).date()
    for j in jobs:
        key = j.key
        # Identical observations need not repeat expensive JD classification.
        signature = (key,j.company,j.title,j.location,j.description,j.posted,j.url,j.salary,j.remote,str(j.employment_type))
        if signature in seen:
            continue
        seen.add(signature)
        def record(message):
            if audit is not None:
                audit[key] = message
        posted = posting_dates.exact(j.posted,today)
        dates[key] = min((d for d in (dates.get(key),posted) if d),default="")
        exclusion = reason(j.title, j.description)
        if exclusion:
            blocked.setdefault(key, exclusion)
            record(exclusion)
            continue
        if config.EXCLUDE_NO_SPONSORSHIP and filters.no_sponsorship(j.description):
            blocked.setdefault(key, "Explicit no sponsorship")
            record("Explicit no sponsorship")
            no_sponsor.add(key)
            continue
        if config.US_ONLY and not filters.location_ok(j.location):
            record("Non-US or unconfirmed US location")
            non_us.add(key)
            continue
        if config.US_ONLY and not filters.confirmed_us(j.location):
            record("Unconfirmed US location")
            non_us.add(key)
            continue
        if chewy.EXCLUDE.search(j.title):
            record("Excluded title")
            continue
        if not (chewy.title_ok(j.title) or re.search(r"\b(?:software developer|software development engineer|(?:front[- ]?end|back[- ]?end|full[- ]?stack|web|application|ui|api)\s+(?:engineer|developer)|sde|swe)\b", j.title, re.I)):
            record("Unrelated job title")
            continue
        if not j.description.strip():
            record("Missing full description")
            continue
        m = matcher.classify(j.title,j.description)
        if not m:
            record("Role classifier did not match")
            continue
        # Fullest qualifying description wins; stable tie break independent of
        # adapter order. Exact posting dates are merged conservatively below.
        preference = (len(j.description.strip()),bool(posted),j.title,j.location,j.url,j.description,j.salary,j.remote,str(j.employment_type))
        if j.company == "Walmart" and walmart_verified({"company": j.company, "job_key": key, "job_url": j.url, "status": "Active"}):
            official_urls[key] = j.url
        if key not in quality or preference > quality[key]:
            row = to_row(j,m)
            out[key] = row
            quality[key] = preference
    for key, exclusion in blocked.items():
        out.pop(key,None)
        if rejected is not None:
            rejected[key] = exclusion
        if audit is not None:
            audit[key] = exclusion
    for key,row in out.items():
        row["posted_date"] = dates[key]
        if key in official_urls:
            row["job_url"] = official_urls[key]
        if audit is not None:
            audit.pop(key,None)
    return out, {"non_us":len(non_us - out.keys()),"no_sponsorship":len(no_sponsor)}


def preview(spec):
    ats, token = spec.split(":", 1)
    jobs = chewy.fetch() if ats == "chewy" else fetch_jobs(ats, token, token)
    matched, ex = match_all(jobs)
    print(f"{len(jobs)} fetched, {len(matched)} matched, excluded: {ex['non_us']} non-US, "
          f"{ex['no_sponsorship']} no-sponsorship\n")
    for r in sorted(matched.values(), key=lambda r: (r["match_tier"], -r["match_score"])):
        print(f"T{r['match_tier']} {r['match_score']:>4}  {r['title'][:50]:<50} {r['role_type']:<10} {r['tech_stack']}")


def fetch_company(c):
    """One Companies-tab row -> list of Job. Fills c['ats_type']/c['board_token'] if discovered."""
    if c["company"].casefold() == "chewy":
        return chewy.fetch()
    html = None
    if not c["ats_type"] or not c["board_token"]:
        c["ats_type"], c["board_token"] = detect_ats(c["careers_url"])
    if not c["ats_type"]:
        if not c["careers_url"]:
            raise ValueError("no careers_url")
        html = custom._fetch_text(c["careers_url"])
        c["ats_type"], c["board_token"] = custom.detect_embedded(html)   # page just embeds an ATS?
    if replacement(c["company"], c["ats_type"], c["board_token"]):
        return migrate(c, fetch_jobs)
    if hold := source_hold(c["company"], c["ats_type"], c["board_token"]):
        raise SourceDrift(hold)
    if c["ats_type"] in ADAPTERS:
        jobs = fetch_jobs(c["ats_type"], c["board_token"], c["company"])
    else:
        if not custom.allowed(c["careers_url"]):
            raise ValueError("robots.txt disallows this careers page")
        jobs = custom.fetch_custom(c["careers_url"], c["company"], html)
        c["ats_type"], c["board_token"] = "custom", "custom"
    if not jobs:
        raise ValueError("0 jobs returned; skipped so nothing gets wrongly closed")
    return jobs


def run(only="all", *, defer_partial=False):
    started = time.monotonic()
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M")
    sh = sheet.connect()
    legacy_ws, companies_ws, log_ws = sheet.ensure_tabs(sh)
    from .catalog import publish, validate_candidates
    publish(sh)
    validate_candidates(sh)
    from .onboard import onboard
    validated = onboard(companies_ws, fetch_jobs, sheet.read_companies(companies_ws))
    from .expansion import run as expand
    validated.update(expand(sh, companies_ws, fetch_jobs, sheet.read_companies(companies_ws)))
    # Step 2.1: pause onboarding other Workday employers while validating Walmart.
    workday_validated = {}
    validated.update(workday_validated)
    errors, fetched_ok, all_jobs = [], set(), []
    complete = set()
    alerts = []
    checkpoint = None
    walmart_stats = None

    if only in ("all", "ats"):
        registered_companies = sheet.read_companies(companies_ws)
        companies = [c for c in registered_companies if c["enabled"]]
        from . import walmart_incremental
        walmart = next((c for c in companies if c["company"].casefold()=="walmart" and c["ats_type"]=="workday"), None)
        if walmart:
            try:
                ws, state, old_count = walmart_incremental.load(sh)
                from .walmart_promotion import candidate_ids, verified_rows
                priority = candidate_ids(sh)
                fetched, walmart_stats = walmart_incremental.collect(walmart["board_token"], state, priority_ids=priority)
                reviewed = verified_rows(sh, walmart["board_token"])
                fetched.extend(reviewed)
                print("Walmart verification:", len(priority), "indexed priorities;", len(reviewed), "reviewed records", flush=True)
                from . import walmart_official
                official_jobs, official_stats = walmart_official.collect(walmart["board_token"], state)
                print("Walmart official careers:", official_stats, flush=True)
                fetched = official_jobs + fetched  # preserve evidence until exact-key matching
                validated[walmart["company"]] = fetched
                workday_validated[walmart["company"]] = fetched
                checkpoint = (ws, state, old_count)
                print("Walmart incremental:", walmart_stats, "next query:", state["query"], "offset:", state["offset"], "pending:", len(state["queue"]), flush=True)
            except Exception as exc:
                errors.append(f"Walmart collection: {exc}")
                signal, action = classify(exc)
                alerts.append(("Walmart", signal, action))
                # Prevent generic fallback or closure after incomplete collection.
                validated[walmart["company"]] = []
                workday_validated[walmart["company"]] = []
        # Indexed employers are refreshed by the dedicated scheduled index step.
        for c in companies:
            if c["ats_type"]=="indexed":
                validated[c["company"]]=[]
                workday_validated[c["company"]]=[]
        before = {c["row"]: (c["ats_type"], c["board_token"], c["careers_url"]) for c in companies}
        blocked = {c["row"] for c in companies if migration_conflict(c, registered_companies)}
        for c in companies:
            if c["row"] in blocked:
                errors.append(f"{c['company']}: Replacement source conflicts with another registered row; manual review required")
                alerts.append((c["company"], "Registration conflict", "Reconcile configured company rows manually"))
        with ThreadPoolExecutor(max_workers=5) as pool:
            futures = {pool.submit(fetch_company, c): c for c in companies if c["company"] not in validated and c["row"] not in blocked}
            for name, fetched in validated.items():
                all_jobs += fetched
                fetched_ok.add(name)
                if name not in workday_validated:
                    if complete_board(fetched):
                        complete.add(name)
                    else:
                        errors.append(f"{name}: Reused board completeness unconfirmed")
                        alerts.append((name, "Incomplete board", "Check adapter evidence; defer closure"))
            for fut, c in futures.items():
                try:
                    fetched = fut.result()
                    all_jobs += fetched
                    fetched_ok.add(c["company"])
                    if c['ats_type'] in ('greenhouse', 'ashby', 'lever') and complete_board(fetched):
                        complete.add(c['company'])
                    if getattr(fetched, "issues", None):
                        # Preserve usable rows, but flag incomplete native responses.
                        # Do not log raw provider content or mark closure complete.
                        errors.append(f"{c['company']}: Partial ATS response; coverage unconfirmed")
                        if fetched.issues.get("source_identity_mismatch"):
                            alerts.append((c["company"], "Source identity conflict", "Verify conflicting ATS board links; defer closure"))
                        else:
                            alerts.append((c["company"], "Incomplete board", "Inspect malformed or missing provider records"))
                        print(f"Partial ATS board: {c['company']}; integrity={fetched.issues}; closure deferred", flush=True)
                    elif c["ats_type"] in ("greenhouse", "ashby", "lever") and c["company"] not in complete:
                        errors.append(f"{c['company']}: Native board completeness unconfirmed")
                        alerts.append((c["company"], "Incomplete board", "Inspect provider evidence; defer closure"))
                except Exception as e:
                    errors.append(f"{c['company']}: {e if isinstance(e, ValueError) else failure_message(e)}")
                    signal, action = classify(e)
                    alerts.append((c["company"], signal, action))
        for c in companies:                      # write discovered ATS info back (main thread)
            if (c["company"] in fetched_ok and
                    (c["ats_type"] not in ("greenhouse","ashby","lever") or c["company"] in complete)
                    and (c["ats_type"], c["board_token"], c["careers_url"]) != before[c["row"]] and c["ats_type"]):
                companies_ws.update([[c["careers_url"], c["ats_type"], c["board_token"]]],
                                    f"B{c['row']}:D{c['row']}", value_input_option="RAW")

    if only != "ats":
        raise ValueError("Chewy pilot supports company boards only")
    if False:
        agg_jobs, agg_errors = aggregators.fetch_all()
        all_jobs += agg_jobs
        errors += agg_errors

    rejected = {}
    audit_reasons = {}
    current, ex = match_all(all_jobs, rejected, audit_reasons)
    print("Eligibility excluded:", len(rejected), flush=True)
    if walmart_stats is not None:
        subset = [j for j in all_jobs if j.company.casefold()=="walmart"]
        wm, excluded = match_all(subset)
        print("Walmart final filters:", excluded, "details evaluated:", len(subset), "matched:", len(wm), "other excluded:", len(subset)-len(wm)-sum(excluded.values()), flush=True)
    dups = len(all_jobs) - len({j.key for j in all_jobs})  # repeated official IDs only
    stats = sheet.update_company_tabs(sh, legacy_ws, companies, current, now, complete, {j.key for j in all_jobs}, rejected=rejected)

    from .discovery_audit import publish_collection
    publish_collection(sh, companies, all_jobs, current, audit_reasons, complete, errors, now)

    from .job_insights import capture
    capture(sh, all_jobs, current, now)

    if checkpoint is not None:
        walmart_incremental.save(*checkpoint)
    log_ws.append_row([now, len(fetched_ok), len(errors), len(all_jobs), len(current),
                       stats["new"], stats["still_active"], stats["closed"], "; ".join(errors)[:500],
                       ex["non_us"], ex["no_sponsorship"], dups], value_input_option="RAW")
    print(f"fetched={len(all_jobs)} matched={len(current)} excluded={ex} dups={dups} {stats} errors={len(errors)}")
    for e in errors:
        print("  !", e)
    print(f"Collection runtime: {time.monotonic()-started:.1f}s; company errors={len(errors)}", flush=True)
    if path := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as out:
            out.write("## Collection metrics (ATS stage)\n\n")
            out.write("| Metric | Count |\n| --- | ---: |\n")
            for label, count in (
                ("Observed requisitions", len(all_jobs)), ("Matched requisitions", len(current)),
                ("Repeated observations", dups), ("Source errors", len(errors)),
                ("New rows", stats["new"]), ("Updated active rows", stats["still_active"]),
                ("Closed rows", stats["closed"]),
            ):
                out.write(f"| {label} | {count} |\n")
            out.write("\nCounts describe this stage, not complete employer coverage.\n")
            out.write("\n" + render_alerts(alerts))
    # Never authorize a mirror after an exception in any write/audit stage.
    # Count real observed rows, not synthetic indexed placeholders.
    finish_collection(errors, {j.company for j in all_jobs}, complete, defer_partial=defer_partial)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--preview", help="ats:token, e.g. greenhouse:stripe (no Google Sheets needed)")
    ap.add_argument("--only", choices=["all", "ats", "aggregators"], default="ats")
    ap.add_argument("--defer-partial-failure", action="store_true", help="Workflow only: require final failure reporting after a recorded partial checkpoint")
    args = ap.parse_args()
    preview(args.preview) if args.preview else run(args.only, defer_partial=args.defer_partial_failure)

