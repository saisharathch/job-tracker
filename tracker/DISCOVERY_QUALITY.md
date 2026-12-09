# Phase 14 — Intelligent matching and discovery quality

The scheduled collection already uses employer-specific discovery, official requisition IDs, bounded verification and indexed discovery. This phase improves the processing of that existing evidence; there are no extra search API calls, crawl schedules, services or secrets.

- Consolidate repeated observations of the exact same requisition key before publication. Identical copies skip repeated classification, and the longest qualifying description wins over short copies. Use the oldest valid exact posting date observed for that key; missing/future dates remain unknown if there is no valid date. Explicit eligibility or sponsorship exclusion evidence from any copy overrides a matching duplicate. Duplicate counts reflect repeated official IDs, not guessed title matches.
- Separate official IDs are preserved even with identical company/title/location. No historical keys, application tracking statuses, notes or existing manual fields are merged/deleted. Existing posting-age, location, seniority and sponsorship requirements remain active.
- Recognize Software Development Engineer titles, including levels. Preferred sections contribute only half weight; later required sections return to normal, and preferred-only skills no longer determine inferred role.
- Resume percentage and missing skills use a shared deterministic alias matcher in both the company records and Top Matches. A family such as SQL/DB is a coarse bucket, not evidence of proficiency in every database. Synonyms do not count twice; optional skills marked * are excluded from the denominator. Missing resume/job evidence is unscored. Existing optional RESUME_SKILLS and RESUME_ROLES settings remain private; no resume upload or paid model.
- Changes take effect when the existing collection, verification and Top Matches stages run. Existing records not reprocessed may retain their previous score until refreshed. No new employer sources are enabled. Discovery Audit retains its existing schema.

## Verify

```sh
python -m unittest discover -s website/tests -p test_discovery_quality.py -v
```

After merge and a successful scheduled collection, compare Discovery Audit repeated-ID counts and the Top Matches score/missing skills with company rows. Distinct requisition IDs should remain visible. Confirm recent eligible jobs and existing application statuses are unchanged except for legitimate eligibility updates. The rules are heuristic, not independent proof that a job is open or that sponsorship is available.


## Phase 52 — ATS board integrity and partial-result recovery

Greenhouse, Ashby and Lever responses now carry explicit completeness evidence while retaining the usual list of parsed jobs.

- Wrong response envelopes or a response with no usable records fail safely. Missing IDs, duplicate IDs, malformed records, incomplete descriptions, invalid listing URLs and Greenhouse total mismatches prevent a batch from being treated as a complete board.
- Valid peers from a partial response still update their confirmed job records. Duplicate valid observations remain available to the existing conservative matching policy, including explicit sponsorship/eligibility evidence. No absent requisition is inferred closed from a partial board.
- The existing Discovery Audit distinguishes collected-but-partial coverage from a complete adapter run. Collection logs show only the company and aggregate integrity issue counts, not the malformed payload. Complete successful evidence is required for automatic onboarding and persisting a newly detected direct ATS source.
- Empty boards remain conservatively unconfirmed in the collector. Workday, SmartRecruiters, indexed and custom collection behavior is unchanged. This is response integrity evidence, not independent proof that an employer's remote board is exhaustive.

No new network requests, paid services, secrets, schedules, Sheets schemas or manual tracking changes. Run the offline integrity tests with `python -m unittest discover -s tests -p 'test_*integrity.py'`; existing Website validation also runs them.


## Phase 53 — Verification queue and incremental publication

- Read enabled company tabs in groups of six, validate response count, returned worksheet identity and headers before selecting any jobs. Missing/mismatched responses fail the verification stage rather than risking row misalignment.
- Skip duplicate requisition keys and rows whose company does not match their tab. Cooldowns only apply to the same company and official URL.
- Before a proposed write, reread the affected tab and resolve the unique current row by key. Defer removed, duplicate, changed or already-tracked records without saving a new cooldown. Preserve current manual fields and write only changed scraper-owned ranges. Confirm unique identity, URL and status on readback.
- This reduces stale-row risk but Sheets does not offer an atomic compare-and-swap across the read and write; simultaneous edits/sorts during that narrow window cannot be fully ruled out. Existing workflow concurrency, readback and manual-column protection remain in place.
- No new official-page requests, schedule, services, secrets, frontend components or schema changes. Run `python -m unittest discover -s tests -p test_verify_jobs.py -v`.


## Phases 54–60 — Final optimization cycle

Explicit expiry is parsed as a date (past UTC date only) or an offset-aware timestamp (past instant). The official structured posting must match its requisition/URL and employer, allowing common corporate suffixes. Ambiguous endpoint errors do not close records. Existing application data and the 30-day browsing window remain intact.

The expansion queue reuses the catalog's additional Greenhouse candidates; no guessed board is activated without existing metadata and complete-adapter checks. The limits remain three attempts per run and 85 registered companies. A candidate's inclusion is not proof of live hiring.

Rank ties favor more matched required skill buckets, then posting age and stable identity. Sponsorship questions and conditional availability do not count as an affirmative statement. These are deterministic evidence rules, not independent visa or hiring guarantees.

Shared six-sheet batches validate the returned worksheet identity and headers before report publication. Snapshot reads likewise validate identity. Safe repeatable requests can recover from transport interruptions with bounded retries; ambiguous append/create requests are not replayed. Invalid report listing URLs are rejected without making network requests, and unsafe output fails the existing publication quality gate. No schema or frontend changes, and no new collection cadence.

Regression tests: `python -m unittest discover -s tests -p test_optimization_cycle.py -v`, `python -m unittest discover -s tests -p test_verify_jobs.py -v`, plus existing website database synchronization tests.
