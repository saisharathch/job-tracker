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
