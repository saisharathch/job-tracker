# Career workspace: Phases 25–34
No subscription, new API credentials, database migrations or increased scraping frequency is required. Existing scheduled verification remains the authority for closing listings. An older posting or failed collection is not proof of closure.

## User workflow
- **Top matches:** expand New-match alerts; select a score threshold and mark reviewed. Alerts are scoped to the current report and UTC posting dates, including the selected review date. They are not background notifications.
- **Browse jobs:** under Advanced filters choose salary information stated or explicitly marked employment type. Salary-range filters match parseable employer-listed USD/$ amounts that overlap your target. Choose explicitly annual, explicitly hourly, or period not stated; no annualization or FX conversion. Employment type is collected from explicit employer evidence where available. A filter may have few/no results. Verify with the employer.
- **Job details:** review posting/observation evidence; check skill match and missing skills; tick preparation steps. Missing skill evidence does not establish that all qualifications are satisfied.
- **Career dashboard:** review application metrics, edit recorded dates, export a calendar file, manage contacts/draft messages and import external leads. Calendar events are all-day because the source contains dates but not times. Contacts/lead links/checklists/preferences stay in account-keyed browser storage, not in Sheets, and are not encrypted or synced across devices. Remove locally stored sensitive information on shared devices.
- **Browser extension:** see [instructions](browser-extension/README.md). No store publishing fee; manual import is intentional.
- **Mobile:** on the Cloudflare website, use the supported browser's install/Add to Home Screen command. A generic offline page is available after successful service worker registration; sign-in and live records need connectivity. No private responses are cached by the service worker.

## After merge smoke test
1. Confirm Cloudflare Pages, Render, and optional Worker deployments. Verify the website validation workflow.
2. Sign in, navigate Top Matches, Browse Jobs, Saved Jobs, and Insights. Verify closed/old jobs remain in Saved Jobs but not recent report lists. Check job detail observation labels.
3. Combine compensation and employment filters with existing filters; confirm result counts and page navigation, and saved search restoration. Apply salary minimum/maximum amounts, choose the pay period, verify overlap with the original pay text, test invalid bounds, and clear the range.
4. Check dashboard totals against Applications, edit a follow-up date and download/import the calendar file. Verify no status-change history is invented.
5. Check preparation boxes, reload, and sign back in. Add and remove a test contact/lead, inspect editable draft, and import a sample external extension export.
6. On a phone, verify navigation, job dialog focus, controls and installation. Disable network after loading, navigate to the root, and verify the offline page exposes no private information.
7. Test a cold Render backend via the Cloudflare website. The existing frontend startup experience remains in place.


## Employer salary and employment evidence (Phases 36–38)

- Browse Jobs and Saved Jobs use explicit ATS employment metadata (Ashby, Lever, Workday, SmartRecruiters and official JobPosting JSON-LD), then labeled description/title evidence where metadata is absent. Unknown or conflicting values are not guessed.
- Salary extraction preserves stated annual/hourly periods and cents. It avoids bonus/equity, mixed currency, one-sided and conflicting text ranges. Structured one-sided pay and foreign currency are displayed when stated but are not included in USD numeric range filters.
- Employment type and pay are visible on job cards/details and Top Matches; Browse Jobs shows employment-type coverage counts. Existing company sheets gain one appended scraper column without shifting application status or notes; old headers remain readable during rollout. No database DDL or paid service is needed.
- Coverage grows as the existing collection and verification jobs successfully revisit listings. Unknown compensation and employment types may remain unknown when employers do not disclose them.

## Phase 39 — Freshness and publication

- The main ATS workflow runs at minute 17 every three hours (UTC); indexed discovery runs on alternate scheduled executions. GitHub scheduling is best effort and employer outages can delay listings.
- After a fully successful collection, the same Actions run invokes the existing optional PostgreSQL import as a dependent job. Manual shadow sync remains available. If the database secret is unset, the import is intentionally skipped; a failed import is reported separately from collection and normal expired/invalidated snapshots fall back to Sheets.
- Clicking **Reload** reads the authoritative Google Sheets data directly, bypassing the browser cache, Render cache, PostgreSQL mirror and Cloudflare edge. Ordinary navigation retains fast cached/mirror reads. Reload does not initiate scraping of employer websites or guarantee a newer employer posting.
- Verify a successful collection and its dependent mirror job in the Actions run. After collection, test Reload in Browse Jobs and Top Matches. No new recurring jobs, credentials, paid services or database migrations are needed.
