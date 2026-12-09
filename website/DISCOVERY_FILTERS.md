# Phase 23 — Discovery filters and evidence clarity

Top Matches, Saved Jobs, Daily Digest and Job Insights now share compact quick filters that compose with the existing company, location, status, search and sort. They operate on the complete already-loaded report before the 20-row display pagination, not on a single visible page. Browse Jobs retains its existing authenticated server-side search and advanced filters.

* Posting dates use UTC calendar days, including today. Unknown, invalid and future dates are excluded only when a date filter is active; date sorting places those records last. Unknown Dates remains a separate review view.
* The 80+ match-score filter uses the stored ranking score for the three reports. Saved Jobs uses its stored resume-skill percentage instead. Zero is a real score; missing or invalid evidence is not scored. None of the scores is a hiring probability.
* Marked active and Sponsorship stated use existing explicit evidence; they do not verify current availability. Check the official job listing to confirm.
* Multiword searches match every term independent of order. Report filters reset when switching views or clearing filters; no local job data is persisted.
* Job detail evidence is grouped by match and requirements. Browse/Saved cards distinguish tracking status from available verification status and hide save/apply shortcuts for applications that have already entered the tracking pipeline. All existing application editing remains available.

No new dependencies, database schema, API requests, collection schedules or paid hosting. The phase does not change the underlying job collection or guarantee live employer data.

Post-deployment: open Top Matches and combine Last 7 days, 80+ match and Marked active. Confirm counts and pagination; reset filters and switch to Saved Jobs to verify resume fit rather than rank score. Inspect job details in Job Insights and confirm official listing links. Check mobile and dark theme; compare saved/exported records against the filters. CI validates offline filtering and builds the frontend.
