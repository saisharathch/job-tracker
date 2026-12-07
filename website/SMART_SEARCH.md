# Phase 15 — Smart job search

Browse Jobs searches the existing approved eligible dataset across all pages. Multiple words must all match, case-insensitively, regardless of order. Role, skill (normalized aliases), stated sponsorship, explicit remote indicator, recent posting date and minimum resume fit can be combined with company, location and status. Date intervals include today (UTC); unknown/invalid dates do not pass a date filter. Remote means the existing record explicitly marks remote, not a promise of work arrangement. Sponsorship labels are evidence, not guarantees.

Recommended ordering ranks known stored resume-skill percentages first, highest to lowest, then newest date; absent/invalid scores come last. It does not infer fit from keyword strength or estimate a hiring probability. 80%+ can be selected independently. Resume scores depend on the existing optional resume settings and scheduled data collection; unscored jobs remain visible when no threshold is set. No additional model API, search API, database writes, secrets or hosting service.

Filters and sort apply before pagination, with global facets, the existing eight-query cache bound and 20-row browser page. The legacy no-limit API response remains supported for unfiltered older clients. Saved Jobs remains uncached; other website views retain their existing filters. Search selection is session-memory UI state, cleared on changing views, with no search history stored.

## Verify after merge

Open Browse Jobs, try a multi-word query, then combine a role, skill, remote and date filter. Click Recommended and inspect the resume fit labels; use 80%+ to exclude unscored records. Change pages, clear all filters, verify Saved Jobs and application status updates. For a mobile viewport, expand Advanced filters and confirm controls wrap and remain usable. Test in both light and dark modes.

CI runs offline API/search/cache regression checks and frontend query-key tests plus the production build. Real job availability/visa support should be verified on the official listing.
