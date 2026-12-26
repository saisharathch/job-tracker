# Automated Job Discovery & Application Management Platform

A Python-based, scheduled job-search platform for US software engineering opportunities. It collects employer career-board data, applies configurable eligibility rules, ranks jobs against a private skills profile, and organizes applications in Google Sheets.

[![Company boards workflow](https://github.com/saisharathch/job-tracker/actions/workflows/ats.yml/badge.svg)](https://github.com/saisharathch/job-tracker/actions/workflows/ats.yml)

**Stack:** Python 3.12 · React/TypeScript · GitHub Actions · Google Sheets API · Playwright · Official ATS APIs · Tavily · Cloudflare Pages/Workers · Render · PostgreSQL

Originally a Chewy-only pilot, this project now supports multiple employers and incremental company expansion. Google Sheets remains the authoritative store; the private responsive React workspace is hosted on Cloudflare Pages, with a Render API and optional PostgreSQL/Cloudflare Worker read path.

## Architecture

```mermaid
flowchart TD
    A["GitHub Actions: scheduled, push, manual"] --> B["Company catalog and onboarding"]
    B --> C["Official ATS and career pages"]
    B --> D["Official indexed discovery via Tavily"]
    C --> E["Eligibility, requisition identity and collection state"]
    D --> E
    E --> F["Company worksheets and verification"]
    F --> G["Recruiter discovery and application synchronization"]
    G --> H["Home and posting-date freshness"]
    H --> I["Private resume matching"]
    I --> J["Top Matches"]
    J --> K["Job Insights"]
    J --> L["Daily Job Digest"]
    G --> M["Application Tracker, Follow-ups and Analytics"]
```

The workflow uses a serialized concurrency group to reduce simultaneous spreadsheet writes. Direct ATS collection is scheduled every three hours in UTC, with indexed discovery on alternating runs (every six hours). It supports manual dispatch, and runs on changes to tracker code, requirements or the collector workflow on main. Test-only and documentation changes do not start a live collection; they are validated by pull-request CI. Actual start times depend on GitHub Actions.

## Implemented features

| Capability | Implementation |
| --- | --- |
| Employer discovery | Greenhouse, Ashby, Lever, Workday, SmartRecruiters adapter and custom career-page support; individual employer coverage varies. |
| Indexed discovery | Walmart, Target and ten additional retail, commerce and healthcare employers through official-domain search evidence. |
| Company expansion | Candidate Greenhouse boards are checked against employer identity and the production adapter before registration. |
| Eligibility | Role, location, experience, seniority, sponsorship and security-related exclusion rules. |
| Posting freshness | Available views use recorded dates aged 0–29 days; missing, invalid, future or older dates are excluded. |
| Verification | Bounded official-page checks, structured job-description enrichment and conservative expiry handling. |
| Resume matching | Private skill profile, estimated experience alignment, role preference and recency; ranked in Top Matches. |
| Job insights | Extracted responsibilities, qualifications, detected skill gaps and application focus with evidence labels. |
| Application management | Persistent application register, interview stages, dates, notes, follow-ups and company statistics. |
| Daily digest | Rolling 24-hour discovery window, refreshed every six hours; high-match, review and unscored categories. |
| Recruiter discovery | Public professional information and search links; no automated outreach. |
| Reliability | Requisition-key deduplication, partial-result handling, cooldowns, persistent caches and manual-field preservation. |

## Company coverage

The Companies worksheet is the source of truth for registered employers and enabled status. Examples include Chewy, Stripe, Ramp, Palantir, DoorDash, Affirm, Chime, Instacart and Coupang.

Indexed discovery covers Walmart, Target, Costco, Home Depot, Lowe's, Best Buy, Nordstrom, Wayfair, eBay, Etsy, CVS Health and PayPal. Indexed candidates are not equivalent to confirmed live vacancies.

The expansion engine has 59 candidate employers, a registration ceiling of 85 companies, up to three candidate validation attempts per run and a seven-day retry interval for unsuccessful checks. These are configured targets, not a claim that every candidate is enabled or has open jobs. Existing disabled companies are not automatically re-enabled. The catalog prioritizes established product, retail, commerce, fintech and technology companies rather than staffing, consulting or excluded large technology employers.

## Eligibility and freshness policy

| Rule | Intended behavior |
| --- | --- |
| Geography | US-based roles, including confirmed US remote; indexed Walmart rows may retain explicitly unconfirmed location evidence pending review. |
| Role | Frontend, backend, full-stack and related software engineering roles. |
| Seniority | Exclude staff, principal, distinguished, fellow, lead, management and higher leadership roles. |
| Experience | Target roles requiring at most eight years; preferred qualifications and alternative requirements are handled heuristically. |
| Sponsorship | Exclude explicit no-sponsorship language; unknown does not mean sponsorship is offered. |
| Clearance | Exclude detected security clearance mentions, including eligibility or willingness to obtain clearance. |
| Security roles | Exclude security-focused titles such as Product Security, AppSec, cybersecurity, cloud security, DevSecOps and IAM; ordinary software roles mentioning secure coding are not excluded on that basis alone. |
| Freshness | Display jobs with a valid recorded posting date less than 30 days old. |
| Applications | Hide applied and other non-actionable tracking statuses from available views; retain history. |

Date extraction accepts explicit absolute dates from structured data and indexed listing excerpts. Indexed refreshes preserve previous dates and prefer older evidence when dates conflict. Relative cached dates and search discovery timestamps are not treated as posting dates. Workday still uses startDate as a fallback, and Greenhouse currently falls back to updated_at when first_published is absent; these fields can differ from original publication dates and are known accuracy limitations.

## Google Sheets workspace

| Worksheet | Purpose |
| --- | --- |
| Home | Company directory, available/new/applied counts, recruiter counts, discovery status and navigation. |
| Company tabs | Job records, eligibility evidence, posting dates, application links, manual tracking status and notes. |
| Company recruiter tabs | Public recruiter information and search links. |
| Top Matches | Ranked eligible jobs, estimated match score, matched/missing skills and verification status. |
| Job Insights | Extractive summaries and application focus; explicitly identifies missing full JD evidence. |
| Daily Job Digest | Newly discovered eligible jobs within the previous 24 hours (Central Time display). |
| Today's Actions | Prioritized application actions. |
| Applied jobs | Generated consolidated view of applied records. |
| Application Tracker | Persistent application register; manual fields in H–L. |
| Application Follow-ups | Due/overdue follow-ups and upcoming interviews. |
| Application Analytics | Application status counts and company statistics. |
| Companies / Company catalog | Employer configuration and candidate validation. |
| Run log / Expansion log | Collection outcomes, errors, onboarding and retry details. |
| Job verification / JD evidence cache | Verification evidence and bounded description storage. |
| Tavily budget / index caches | Shared request accounting and incremental discovery state. |

Supporting worksheets may be hidden by the optional compact navigation script. Use the Google Sheets tab menu to reveal them. Home includes links to Top Matches (K1) and Daily Job Digest (K2).

### Daily usage

1. Check Home and Run log after the scheduled run; a successful workflow does not establish complete coverage.
2. Open Daily Job Digest for new opportunities and Top Matches for prioritization.
3. Review Job Insights and the official job description before applying.
4. Set tracking_status in the relevant company worksheet to Applied, Interview, Offer, Rejected, Accepted or Withdrawn as appropriate. Keep notes there.
5. In Application Tracker, enter the actual application date, interview stage, next interview date, follow-up date and application notes (columns H–L).
6. Review Application Follow-ups and Application Analytics. Follow-up suggestions appear after seven days for applied jobs with a known application date and no scheduled follow-up.

Do not edit generated views as a substitute for updating the source company row. Existing application dates are not invented during import. Deduplication uses requisition keys and, for application suppression, normalized exact URLs; similar titles alone do not establish duplicates.

## Resume matching

The ranking engine uses the configured skills profile and detected technology terms, with aliases for common technology names. Scoring weights are 40 for skills, 25 for available indexed experience estimates, 20 for role alignment and 10 for recency. Scores are normalized across available components; domain scoring is not implemented. Jobs with insufficient skill evidence remain unscored. Active jobs are ranked ahead of pending-verification candidates.

A score is an estimated compatibility indicator, not an interview probability or proof that a candidate meets every requirement. A score of 80 or higher is labeled High match in the digest.

## Setup

Existing deployments do not need a new spreadsheet or a repository reset.

### 1. Google Sheets and credentials

For a new deployment, create a spreadsheet, enable the Google Sheets API in a Google Cloud project, configure a service account and share the spreadsheet with its service-account email as Editor. Create a JSON key only if allowed by your security policy. Keep the spreadsheet and credentials private.

### 2. GitHub Actions secrets

In repository Settings → Secrets and variables → Actions, configure the following repository secrets.

| Secret | Purpose |
| --- | --- |
| SHEET_ID | Spreadsheet ID from its URL. |
| GOOGLE_CREDENTIALS | Service-account JSON credentials. |
| TAVILY_API_KEY | Optional indexed discovery and recruiter search; needed for those live search features. |
| RESUME_SKILLS | Optional comma-separated technical skills, for example Java,React,Python. |
| RESUME_YEARS | Optional numeric experience, for example 6. |
| RESUME_ROLES | Optional comma-separated role preferences, for example Backend,Frontend,Full-stack. |

Never commit service-account keys, API keys, resume documents, personal contact information or spreadsheet data exports to a public repository. The resume secrets contain private matching configuration, not a full resume. Secret edits are picked up by the next run; they do not by themselves trigger the workflow.

### 3. Run and validate

Open [GitHub Actions](https://github.com/saisharathch/job-tracker/actions) and select **Company boards (ATS + custom pages)**. Use Run workflow for initial setup if required, or allow the existing schedule to run. Verify the generated worksheets and repeat a collection to check that requisition IDs and manual fields are preserved.

Optional: install the bound navigation script in [apps_script/Code.gs](apps_script/Code.gs) through Google Sheets Extensions → Apps Script. It enables company navigation checkboxes and compact mode. The currently installed script may hide newer tabs when compacting; reveal them from the Sheets tab menu.

### 4. Developer validation (optional)

```bash
python -m pip install -r requirements.txt
python -m playwright install chromium
python -m unittest discover -s tests
python -m tracker.main --preview chewy:chewy
```

Preview does not require Google Sheets credentials. Full scheduled execution does. The main collector now runs the full offline collector regression suite in one preflight before Chromium installation and any credentialed collection or publication. Failed preflight or browser setup blocks all live writes; independent report stages can still finish after a later collection-stage failure, but the database mirror requires the whole collector job to succeed. Manual live collection is restricted to main. Live availability and site behavior cannot be guaranteed by synthetic tests.

## Scheduling, resource limits and safety

| Setting | Current configuration |
| --- | --- |
| Scheduled collection | Direct ATS every three hours (minute 17 UTC); indexed discovery every six hours |
| Workflow timeout | 30 minutes |
| Tavily allowance | 600 reserved search requests per UTC month, shared across indexed discovery and recruiter search |
| Official-page verification | Up to 12 selected jobs, 2 per host and 24 HTTP requests per run |
| Verification recheck | Typically 7 days on successful descriptions, 2 days on temporary failures |
| Expansion | Up to 3 candidate boards per run; ceiling of 85 registered companies |

The Tavily allowance is local accounting, not a reading of provider credits or billing. Failed requests may consume reservations. Additional direct ATS onboarding does not require Tavily searches. The project respects configured request caps and cooldowns; it does not attempt to bypass blocked access. Aggregator automation is disabled and no Apify account is required.

## Troubleshooting and known limitations

| Symptom | Explanation / action |
| --- | --- |
| Company shows zero available jobs | Review discovery status, Run log and posting-date evidence; missing dates and eligibility restrictions can hide candidates. |
| Chewy pagination repeats or a JD is missing | Partial usable results are retained; no complete-board closure is inferred. If no usable data is returned, an error can still occur. |
| Walmart cooldown or HTTP 429 | Requests are deferred; do not reset cooldowns to force access. |
| Pending verification | Indexed evidence is incomplete; open the employer's official link and confirm application availability, location and requirements. |
| Home header mismatch | Preserve the expected A–J headers and Top Matches in K1; avoid renaming generated headers. |
| Blank resume scores | Verify RESUME_SKILLS configuration and available job technology evidence. |
| Missing Job Insights | Check the workflow step outcome; it currently depends on overall success. |
| Workflow failure | Inspect the actual failing step and Run log. A partial company failure can still produce a failed run after valid records have been published. |
| Missing worksheet | Confirm its generation step succeeded and check hidden tabs. |

Career sites may change markup, require JavaScript, block requests or omit structured descriptions. Indexed snippets can be incomplete or stale, and eligibility heuristics can misclassify requirements. A valid posting date or structured description does not guarantee that applications are accepted. Closure is conservative and depends on source completeness or explicit expiration evidence. Always confirm details on official employer pages.

The tracker does not apply to jobs, send recruiter messages, send email reminders or guarantee sponsorship. Application follow-ups and the digest are spreadsheet-based. The current public repository contains code, not private application data.

## Roadmap

- Improve original posting-date provenance, including removal of unreliable update-date fallbacks and better Workday date evidence.
- Improve experience requirement parsing, location confirmation and cached-index verification.
- Validate matching scores and application statistics against real records.
- Optimize request pacing, spreadsheet calls and workflow runtime as employer coverage increases.
- Complete regression coverage for newer modules and improve partial-failure reporting.
- Website MVP: React/TypeScript frontend and FastAPI backend implemented; Render deployment and live Google authentication require owner configuration and validation.
- Optional explicitly authorized daily notifications and richer application analytics.

## Repository structure

```text
.github/workflows/ats.yml     Scheduled orchestration
tracker/main.py               Official board collection
tracker/adapters.py           ATS adapters
tracker/chewy.py              Chewy career-page adapter
tracker/workday.py            Workday adapter
tracker/expansion.py          Employer onboarding
tracker/eligibility.py        Eligibility rules
tracker/posting_dates.py      Date extraction
tracker/posting_freshness.py  Available-view freshness
tracker/verify_jobs.py        Official-page verification
tracker/top_matches.py        Resume ranking
tracker/job_insights.py       Description insights
tracker/application_management.py
tracker/daily_digest.py
tracker/sheet.py              Spreadsheet persistence and views
apps_script/Code.gs           Optional spreadsheet navigation
tests/                        Regression tests
```

## Project status

The platform has progressed beyond the original pilot and has completed scheduled runs. Employer coverage, date accuracy and live data completeness remain dependent on source availability. Review the workflow logs and spreadsheet evidence before treating a result as verified.


## Private website: deployment on Render

The website is separate from scheduled discovery. It reads generated spreadsheet views and allows authenticated edits to the five existing manual application fields. It does not apply to jobs, change application statuses, send messages, or run discovery.

1. Sign in at https://dashboard.render.com/ with GitHub and create a Blueprint from `saisharathch/job-tracker` on `main`. Review `render.yaml`, pricing and the requested environment variables.
2. Enter `SHEET_ID` and `GOOGLE_CREDENTIALS` in Render's environment settings using your existing spreadsheet ID and original service-account JSON. Never commit credentials, paste them into chat or put them in frontend environment variables. The service account must have access to the spreadsheet; editor access is needed for application edits.
3. Enter `ALLOWED_EMAILS` as your exact authorized Google account email (comma-separated if intentionally sharing the same tracker). All allowed accounts access the same data.
4. In Google Cloud Console (https://console.cloud.google.com/), configure Google Auth Platform branding and audience, add your account as a test user when using an external testing app, and create an OAuth client of type Web application. Add the exact HTTPS Render service origin under Authorized JavaScript origins (no trailing path). The website uses Google Identity Services ID tokens, not a redirect-based authorization-code flow; no OAuth client secret or redirect URI is needed for this implementation.
5. Copy the OAuth client ID into Render's `GOOGLE_CLIENT_ID` environment variable. If Render asks for it before assigning the URL, use a temporary placeholder and replace it after creating the OAuth client; authentication will fail until configured. Save changes and deploy.
6. Inspect build logs: Python dependencies, seven mocked backend regression tests, TypeScript checking and Vite build must succeed. Then visit the assigned HTTPS URL and sign in. Confirm Top Matches and Applications load, an unauthorized account is denied, and application edits update only intended cells.

The production build and start commands are defined in `render.yaml`. The website caches reads for up to five minutes; follow-up calculations refresh with the existing scheduled tracker. ID tokens are held in browser memory and sign-in is required again when the session expires or the page reloads. The API verifies Google token audience and verified email server-side. Keep the spreadsheet private; the public repository contains source code only.

### Website verification

From the repository root, with Python and Node installed, developers can run:

```sh
pip install -r website/requirements.txt
python -m unittest discover -s website/tests -v
cd website/frontend
npm install
npm run build
```

These tests mock Google authentication and spreadsheet access. Passing them does not establish that production credentials, OAuth origins, hosting or live data access are configured correctly.

### Discovery audit (Phase 8.9 / Phase 9)

Discovery Audit and Discovery Exclusions report direct collection evidence and primary rejection reasons. Unknown Posting Date is a separate manual-review view; its records are not promoted into the 0–29 day main views. Indexed stages are separate and audit counts are not independent career-site coverage percentages. Greenhouse uses original publication metadata or explicit labeled posting-date evidence, not updated_at. Workday and SmartRecruiters detect repeated pagination results. The cumulative daily Tavily allocation retains the 600-request monthly ceiling. Phase 9 remains incomplete; additional coverage and discovery health improvements are outstanding.


### Website Phase 10 — PostgreSQL efficiency

- Authenticated read requests perform one autocommit SELECT per database read, without an extra connection health probe or transaction commit. Authorization is still checked against the sessions table on every cookie-authenticated request. A dropped connection is retried once for reads only; writes remain transactional and are never replayed.
- Snapshot imports pipeline inserts and validate the actual persisted JSON and digests in small batches (eight snapshots per validation query). The complete-generation timestamp and eight-hour freshness cutoff are unchanged. All validation must succeed before the sync run is published.
- Website edits batch normalized shadow upserts and avoid updating unchanged job/application payloads. Sheets remains authoritative and mutable views continue to read it.
- Two small B-tree indexes support generation membership checks and old sync-run cleanup. The existing Supabase shadow sync workflow creates them idempotently; fresh installs get them from database/schema.sql. No extra database, extension, recurring workflow, or paid service is required.

**After merging:** allow the Render deployment and run **Supabase shadow sync** manually once (or wait for its next scheduled trigger) with the existing secrets. Confirm the workflow prints validated snapshot counts and the existing database storage guard remains below its limit. Visit Browse Jobs, Top Matches and Applications; verify the sync timestamp, pagination and edits, then reload and confirm the session still works. For authenticated API requests, compare the Server-Timing app duration in browser DevTools against a warm baseline; actual speed depends on the hosting/network and data size. Website validation runs the mocked regression suite; it does not measure production latency.


### Website Phase 11 — Incremental collection and synchronization

- Every scheduled collection still checks the live employer sources: no company is skipped based on an old cache. Collection writes only changed scraper-owned cells (including current last-seen and missing-run evidence), merges adjacent changes, leaves tracking status/notes untouched, and avoids sorting sheets already in descending ISO-date order.
- Reuses worksheet directories and presentation metadata within a publication run; existing correct filters and conditional formatting are retained. New/migrated tabs keep the original setup and validation.
- The shadow importer reads Sheets in small batches, retains rectangular formatted values and fails on incomplete batch responses. For snapshots with matching content digest and row count, only the generation timestamp is updated; changed content is uploaded in full. Every snapshot is still validated against the source before publication; a validation mismatch triggers a full rewrite and revalidation in the same transaction. Normalized upserts, history, storage guards and website freshness fallback remain unchanged.
- Existing cron schedules, free hosting, request budgets and secrets remain unchanged.

After merge, check the existing collection workflow logs for `Incremental company publication` and the shadow sync logs for `Snapshot payloads written` and `reused`. Counts describe work avoided, not measured latency. Verify new/closed jobs, application notes/status, and the website's last successful synchronization timestamp.


### Website Phase 16 — Application planner

Open **Application planner** under TRACK. It uses the same authenticated, uncached Application Tracker endpoint as Applications and the board. No new view endpoint, database table, dependency, scheduled workflow, notification permission or paid hosting is needed. Counts are computed in the browser from the current register, independently of the scheduled analytics/follow-up worksheets.

- Overview: current status pipeline, active applications, due/overdue follow-ups, interviews through the next seven days (including today), suggested follow-ups and applications dated within the last seven/30 calendar days (including today). UTC date-only calculations match the tracker schedule; invalid/missing dates are not guessed. Counts are global; search and filters affect the action queue only.
- Action queue: due/overdue follow-ups, suggested follow-ups after seven days for Applied jobs with no follow-up date, upcoming interviews, past interviews requiring review, and scheduled follow-ups. Only Applied, Interview and Offer statuses are actionable. Completed interview stages suppress interview reminders. Select Interviews, Follow-ups or All reminders to see later dates.
- Edit an application directly from a reminder. The date shortcuts set a draft follow-up date seven days from today or clear it; save explicitly to persist. Clearing a follow-up for an older Applied job can cause a suggested reminder to reappear. Past interview reminders disappear when the date is cleared or the stage is marked Completed. These are in-app reminders, not email or push alerts.
- Website edits now send the original values of changed columns. If those cells have changed before the server reads the register, the server rejects the stale edit (409) without overwriting them. Cancel, reload and review before editing again. Other columns remain untouched. This is an optimistic conflict check, not an atomic Google Sheets compare-and-swap for external concurrent edits; legacy clients without expected values remain supported.

After merge, open the deployed website and verify the planner on desktop and mobile. Using an existing application, set a follow-up date via the editor, save, and verify the corresponding queue entry after refresh. Compare the pipeline counts with the application register; move a completed application to its correct status and confirm it no longer generates reminders. The existing scheduled workflows and free tiers remain unchanged.


### Website Phase 17 — Personal productivity

- **Browse jobs → My saved searches:** name and save the complete current search, including query, company, location, status, sort, role, skill, sponsorship, remote filter, date window and minimum resume fit. Apply resets to page one and uses the existing authenticated search; no job result is stored with a preset. Up to 12 named presets per browser/account; delete unwanted presets explicitly.
- **Application planner → Weekly application goal:** enter an optional whole-number goal of 1–500 applications per week. It compares the current Monday–Sunday UTC week with the previous complete week, displays seven daily counts and counts each tracked job key once using its recorded application date. Future, missing and invalid dates are excluded; terminal statuses still count as applications. Future days are marked with a dash. Clearing the goal leaves activity tracking available.
- **CSV export:** Browse jobs exports the currently loaded page (not all server-side matches); Saved jobs exports all matching saved records; Applications, Board and Planner export all application records matching the current search and filters, not merely the reminder queue or visible page. Export only when the current request has succeeded; private application notes are excluded unless explicitly included. Exports quote cells, escape embedded quotes and prefix potential spreadsheet formulas with an apostrophe. Files are generated locally; no external upload or new export API.
- Presets and goals persist in origin-local browser storage scoped to the signed-in email, not between devices. No tokens, application records or notes are persisted by this feature. Browser storage is not a confidentiality boundary on shared devices; clearing site storage removes preferences. CSV files may contain private data; store them securely.
- Existing free hosting, permissions, database schema, caching and job collection schedules are unchanged. No new dependency or recurring request.

After merge, save a filtered job search, change filters and reapply the preset; reload and confirm persistence. Set a weekly goal, check dated applications against the UTC week and export matching applications with and without notes. Confirm the CSV opens correctly for commas, quotes and multiline text. Verify the controls at desktop and mobile widths.


## Career workspace enhancements (Phases 25–34)

The private website is available at [Job Tracker](https://job-tracker-ekl.pages.dev/). Sign in with an authorized account. The following features use the existing services and require no new paid subscriptions.

| Phase | Capability |
| --- | --- |
| 25 | Recent job insights, explicit closure filtering, and last-observed evidence. Saved and historical records remain intact. |
| 26 | Career dashboard with application activity, due follow-ups, weekly goals and shortcuts. |
| 27 | Per-job application preparation checklist, stored locally. |
| 28 | Stored resume fit, matched skills and skills to review; no new AI service or resume upload. |
| 29 | Salary-information and explicit employment-type filters before pagination. Missing metadata remains unknown. |
| 30 | Browser-local recruiter contacts and editable outreach drafts (never auto-sent). |
| 31 | Recorded application activity and calendar-file export for scheduled interviews and follow-ups. |
| 32 | In-app Top Matches alerts by posted date and score; no background push or email. |
| 33 | [Unpacked Chromium extension](website/browser-extension/README.md) and manually imported external job leads. |
| 34 | Installable web app with a generic offline screen; private data is not cached by the service worker. |

See [career workspace usage and verification](website/CAREER_WORKSPACE.md) for setup, limitations and expected behavior.

## Phase 35 — salary-range search

Browse jobs → Advanced filters supports minimum and maximum advertised USD/$ pay, separated into explicit annual, explicit hourly, and unspecified periods. Filtering uses range overlap before server pagination, counts parseable evidence, retains raw pay text, and works with saved searches. No exchange-rate or hourly-to-yearly conversion, inferred missing salaries, new service, or schema migration. Verify amounts and employment terms on the employer listing.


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


## Phase 40 — Smooth automatic data refresh

- Automatic refresh uses the normal optimized read path, including newly completed mirror generations. Only manual **Reload** forces Google Sheets. A normal Render cache hit may lag by up to its existing 60-second TTL.
- While signed in and visible, the current view refreshes at most once per minute automatically (focus, visibility, reconnect and timer events share a cooldown). Edits, saving and drag operations defer automatic refresh. Generation changes can trigger an additional refresh.
- Refreshing the same request keeps its last successful results in memory for up to 15 minutes within the same UTC date. Other accounts or filter/page keys cannot reuse that response. A failed refresh shows a concise retry message and disables record-changing controls until fresh data arrives. No private persistence or extra hosting is added.
- Validate by leaving Browse Jobs open during a scheduled sync, switching tabs and returning, and using Reload. The current rows should stay visible during a same-page refresh. In DevTools, ordinary reads have no `refresh=true` parameter; manual Reload does. Disconnect temporarily and confirm recovery without losing the current results on a short interruption. No employer posting frequency or live source coverage is guaranteed.


## Phases 41–50 — Automated quality and operations checks

Every pull request now runs the offline collector suite, website regressions, PostgreSQL integration, frontend/Worker tests, production build, Python coverage floor (30% initial baseline), deterministic JavaScript bundle budget, Ruff/ESLint correctness lint, high-confidence/high-severity Bandit checks, actionlint, Gitleaks, Playwright desktop/mobile and critical axe accessibility tests, and a synthetic encrypted PostgreSQL restore. The **Tracker quality gate** job aggregates blocking checks; it runs even on documentation-only PRs. Dependency audits, frontend unit-test coverage and Lighthouse startup-shell measurements establish advisory baselines; findings should be reviewed, not treated as a clean security/performance certification.

- Collection verifies generated Top Matches and Daily Job Digest schemas, exact duplicate/missing requisition keys, posting freshness and identity. Invalid job URLs and missing compensation/employment evidence are counted as warnings; incomplete or unavailable employers are not treated as vacancies. Aggregate metrics are written to the Actions summary, without job records or private profile data. Existing brand/career-link catalog tests run in the backend/frontend suites.
- Production health runs daily, manually, and after successful main/explicit production deployment-status events when delivered. It checks the fixed public Pages shell, proxied API liveness and unauthenticated denial; this is a public smoke check, not proof that a particular revision deployed. Daily/manual runs separately report the latest completed main collection's outcome and a successful mirror-import step within eight hours; an older success cannot hide a newer failure. After each completed main collector workflow (including failures), a metadata-only check validates that exact run without waking Render. These checks verify workflow evidence, not a direct private database read. No paid monitor or keepalive is needed.
- Synthetic backup recovery runs on every PR and uses a disposable database; real encrypted backup artifacts remain private and require the existing encryption key. A successful rehearsal does not prove that the latest production backup is restorable.
- To enforce before merge, configure the repository ruleset or branch protection for main to require **Tracker quality gate** (after its first successful run on the PR). This is a repository settings change and is not made by the workflow. Do not bypass a failed gate; inspect each job's summary. For rollback, revert the offending PR on a new branch, wait for the gate and redeploy; never restore a production database without a separately authorized recovery plan.
- No new hosting, paid API, production credentials on PRs, or database schema changes. GitHub-hosted Actions consume execution minutes; PR concurrency cancels superseded validation runs.


## Phase 51 — Company directory

The private React workspace now includes **Discover → Company directory** (mobile: **More → Company directory**). It separates enabled employers from disabled registrations, unregistered indexed targets and automatic Greenhouse onboarding candidates. Search by employer/source/status, sort by eligible available jobs or newly discovered jobs, open the company career link, or jump to Browse jobs filtered to that employer.

- The existing posting-freshness stage generates a compact Company Directory report from the authoritative Companies registry, the already-read company rows and collection audit/search logs. It uses the same job eligibility and deduplication as Browse jobs; no additional employer crawling, API subscriptions, workers or databases are required.
- Available and pending counts are captured at report publication. New / 24h counts first-seen timestamps on currently eligible jobs, not employer posting times. Missing company tabs or unknown values are not represented as zero. The report is read-only in the authenticated API and uses the regular snapshot/cache path with authoritative Sheets reload.
- Last successful search is conservative: a complete direct adapter run or an actual successful indexed search. Partial or failed runs preserve earlier successful evidence. Cache-only refreshes do not advance search timestamps. Target attempt logging begins with this phase; older search times may be unknown. Walmart's direct audit does not establish indexed search coverage.
- Scheduled windows are calculated in UTC (minute 17 every three hours for direct collection, every six hours for the indexed workflow) and shown in local time. Indexed companies rotate subject to the shared free quota, and GitHub scheduling can be delayed. These are workflow windows, not guarantees of an individual company search.
- The first directory report is generated by the next collection after merge. If the report is unavailable, use Reload after that run. No secrets, manual application cells or deployment configuration changes are required.

## Phase 52 — Jobs-first workspace and safer ATS collection

The default workspace puts job cards and details first: one compact title row, search, Filters, view toggle and Reload. Large duplicate metrics, quick-filter banners, alert panels and export controls no longer occupy the default results view. Select **Filters** to access company, location, status, sort, existing advanced/salary/employment filters and saved searches; select **Done** to collapse them without clearing selections. The active-filter count remains visible. Use the three-dot **More tools** button for alerts and CSV export where applicable. The Company Directory also keeps its technical search evidence behind **Search details**.

Greenhouse, Ashby and Lever now retain usable records from partial responses while declining absent-job closure or automatic onboarding from incomplete evidence. Existing schedules, free hosting, authentication and manual application data remain unchanged. See `tracker/DISCOVERY_QUALITY.md` for integrity rules and tests.


## Phase 53 — Quieter, safer official-job verification

The existing verification stage batches company-sheet reads in groups of six instead of reading each company individually. It skips ambiguous requisition keys, re-resolves selected jobs by identity against the current company sheet before writing, and defers changed records rather than applying old evidence. Only changed scraper-owned cells are written; no-op verification avoids job-sheet writes. An updated official URL is eligible for a fresh check without waiting for the previous URL's cooldown.

The website layout, verification request caps, collection schedules, free hosting and required secrets are unchanged. See `tracker/DISCOVERY_QUALITY.md` for the safeguards and test command.


## Phases 54–60 — Final background optimization cycle

- **54 — Expiry accuracy:** a matching official structured posting must corroborate the employer before an explicit expiry can close it. Parse full timezone-aware deadlines; reject malformed dates and conflicting URLs. Access errors, redirects, 404/410 and missing structured evidence do not prove a requisition closed.
- **55 — Employer coverage:** extend the existing Greenhouse expansion queue from 59 to 68 candidates using the existing catalog, excluding already-onboarded first-wave candidates from the additional pool. Keep the three-attempt-per-run and 85-company caps and employer metadata/complete-board verification. Candidates are not enabled until validated; no guarantee of new live coverage.
- **56 — Ranking:** equal scores prefer broader matched core-skill evidence, then recency and stable identity; recognize common software-engineer role labels and ignore invalid resume-year settings.
- **57 — Sponsorship:** distinguish explicit statements from questions, conditional availability and uncertain wording; explicit negative evidence still takes precedence. Unknown does not mean ineligible or confirmed sponsorship.
- **58 — Synchronization:** share bounded, identity-checked company-sheet reads across verification, Top Matches and Daily Job Digest. Validate returned sheet identities during database snapshot collection before publication.
- **59 — Recovery:** retry transient transport failures only for repeatable Sheets operations with bounded backoff. Preserve the existing schedules and do not replay ambiguous append/create operations or unsafe batch writes.
- **60 — Report safety:** reject malformed or credential-bearing listing URLs from generated ranked reports, recheck digest URL/company identity, and fail the report quality gate if an invalid link survives publication. Missing salary/employment remain warnings.

No paid service, secret, extra collection schedule, new database schema or UI controls. The existing offline regression and quality gate validate the changes. Live employer coverage and production timings can only be measured after successful collection and synchronization.


## Phase 61 — Backup readiness and recovery safeguards

The encrypted backup workflow now identifies missing or malformed configuration before running any database commands. A missing secret is an explicit failure, not a successful backup. Production backups run only from main, and the production workflow and disposable PostgreSQL restore rehearsal use the same streaming encryption helpers. Partial dump streams cannot replace an existing archive; ciphertext and archive format must pass verification before upload. Diagnostics identify the failed stage without printing database errors that may contain credentials. No change to hosting, backup cadence or 30-day artifact retention.

To enable production backups, configure repository Actions secrets:

- `DATABASE_URL`: the existing authorized PostgreSQL connection URI (the mirror may already use it).
- `BACKUP_ENCRYPTION_KEY`: a securely generated 64-character hexadecimal value. If no recovery key exists, generate one on your own device with `openssl rand -hex 32`. Store it in your password manager or other secure recovery location outside GitHub before adding it as an Actions secret. If an existing key protects prior archives, keep it; do not replace it casually. Never paste keys into chat, source code or logs.

Then run **Encrypted tracker backup** manually on main and confirm that both the configuration step and encrypted artifact upload succeed. A successful backup verifies the archive format and ciphertext integrity, not an actual production restoration. The CI rehearsal restores only synthetic data and verifies session exclusion and row-level security; a real recovery requires a separately authorized plan.

Offline tests: `bash scripts/test_backup_archive.sh` (GPG required); the existing CI also runs `bash scripts/rehearse_backup.sh` against a disposable PostgreSQL instance.


## Public job board (Phase 65 — opt-in)

The public board is a **separate React/Vite static application**, not a public mode
of the private workspace. Visitors can browse, filter, bookmark (browser-only),
and follow official employer listings without accounts, Render, Sheets, or the
private database. The initial catalog is a curated subset of software jobs from
the existing collector, not a comprehensive job search engine. Employer posting
dates and collection freshness are different; the UI hides observations older
than eight hours and postings 30 days old or older.

### Safe launch checklist (free Cloudflare Pages)

1. Review each employer's source terms and redistribution permission. Populate
   `website/public-board-sources.json` only for sources approved to republish
   the listed metadata. Each entry requires exact collector company name and
   source, an HTTPS employer/ATS listing URL prefix ending with a slash and
   containing an employer-specific path, HTTPS careers URL, and a nonempty
   documented review reference. Example (synthetic, not an approval):
   ```json
   {"sources":[{"company":"Example","source":"greenhouse","listing_prefix":"https://job-boards.greenhouse.io/REVIEWED_BOARD/jobs/","careers_url":"https://careers.example.com/","review":{"basis":"employer_permission","reference":"REPLACE_WITH_NON_SENSITIVE_REFERENCE","reviewed_on":"YYYY-MM-DD","review_by":"YYYY-MM-DD"}}]}
   ```
   The committed list is intentionally empty. Sources using query-string or
   encoded URLs are not yet eligible. Do not approve private or affiliate links.
2. Create a **new** Cloudflare Pages Direct Upload project named
   `job-tracker-public` on the free plan. Do not reuse the private Pages project.
   The provider assigns its actual public URL.
3. In GitHub Actions repository secrets, keep the existing `SHEET_ID` and
   `GOOGLE_CREDENTIALS`, and configure `PUBLIC_BOARD_CLOUDFLARE_TOKEN`
   (Pages deploy permission, dedicated account scope) and
   `PUBLIC_BOARD_CLOUDFLARE_ACCOUNT_ID`. Never place keys in the frontend.
4. After review, set the repository Actions variable `PUBLIC_BOARD_ENABLED`
   to `true`. Run **Publish public job board (opt-in)** manually on main.
   Verify the public project in an incognito browser and inspect its network
   response `/jobs.json`: only approved employer job metadata should exist.
   Subsequent successful scheduled collections publish automatically (roughly
   every three hours; some indexed sources run every six hours). Failure leaves
   the previous snapshot in place; stale observations are hidden by the UI.
5. Keep the private repository and private account policies unchanged.
   Search-engine indexing is deferred (`robots.txt` discourages indexing; it
   is not access control). Published JSON is public and may be copied or
   retained in deployment history. Disable the variable and remove affected
   public deployments if approval changes. Remain within the free Pages and
   existing Actions quotas; no new paid database or API is required.

For offline development (no secrets), run `npm install` and
`npm run build:public` in `website/frontend`. The committed snapshot is an
empty placeholder; never commit generated real snapshots. The output is
`website/frontend/public-board/dist`, separate from private `dist`.
The public exporter uses an explicit field allowlist, rejects stale, inactive,
unapproved and unsafe URLs, excludes account data, tracking notes, private IDs,
resume matching, recruiters and descriptions, and fails closed for missing
approved worksheets. Public user accounts and per-user application tracking
are not part of this release.


### Employer listing link health (Phase 66)

The six-hour ATS run also performs a rotating, advisory audit of exact native Greenhouse, Lever, Ashby and SmartRecruiters requisition links for currently eligible listings. It uses existing GitHub Actions and Google Sheets (no new secrets, services or paid API). Each pass checks at most 12 listings, three per host and 18 total HTTP requests including robots.txt, with no redirect following. Unsupported custom URLs are counted but not fetched; Walmart retains its dedicated official-careers verification pipeline.

See the **Job Link Health** generated worksheet and **Audit employer listing link health** Action step summary for coverage and outcomes. A successful HTTP response indicates reachability, not proof that a vacancy remains open. Two 404/410 observations on the exact same URL at least six hours apart flag a review; rate limits, access failures, redirects and robots restrictions do not imply that a job closed. No source listing, application, or website UI is modified by this audit. Coverage is gradual, not a full scan every six hours. Audit failures are advisory and do not block the main data publication.


Public listing generation requirements: [Phase 75 public data quality](website/PUBLIC_DATA_QUALITY.md).

## Phases 67–73 — Public launch and reliability

The private workspace remains unchanged and authenticated. The public site has a separate build and does not call Render, Supabase, Sheets, or the private API from the browser. It includes a searchable link-only directory of 15 employer career pages, even when no listing data is published, optional on-device title-keyword ranking (not a resume fit score), saved jobs, accessible controls, and compact expandable locations. No public accounts or resume uploads are introduced.

**Free Cloudflare Pages launch (directory-only):**
1. Create a separate **Direct Upload** Pages project named `job-tracker-public` in Workers & Pages (do not change the existing private Pages project).
2. In GitHub Actions secrets, set `PUBLIC_BOARD_CLOUDFLARE_TOKEN` to a dedicated Pages edit API token and `PUBLIC_BOARD_CLOUDFLARE_ACCOUNT_ID` to that account ID. Keep secrets out of Git and the frontend.
3. Set repository Actions variable `PUBLIC_BOARD_ENABLED=true`; leave `PUBLIC_BOARD_LISTINGS_ENABLED` unset/false. Run **Publish public job board (opt-in)** on main. This publishes a static directory using the committed empty snapshot, without reading private Sheets. The Pages dashboard shows the actual public URL.
4. Test the public URL in a signed-out browser, company links, mobile layout and `/jobs.json` (must contain an empty jobs list). For later directory-only public changes, Phase 84 automatically publishes on relevant main merges; the manual publish workflow remains available.

**Optional live listings:** Review actual employer redistribution permissions and add approved sources to `website/public-board-sources.json`. Enable `PUBLIC_BOARD_LISTINGS_ENABLED=true` only after that review. The successful scheduled ATS workflow then publishes approved, current listings automatically using existing Sheets credentials. Freshness is enforced at export and render. Repeated recent 404/410 evidence on the same requisition temporarily holds that listing from the public export; private application records are never altered. Duplicate exact URLs are resolved deterministically, with conflicting employers omitted. This is not a guarantee of vacancy availability. No employer permissions are presumed; the approval list is intentionally empty initially.

The Actions summary also reports employers with no successful collection or a success older than 18 hours, using existing Company Directory evidence. The validation workflow checks the separate public output's file allowlist, JSON schema, and JavaScript size. Public publishing remains opt-in and the directory requires no paid backend. The free tier has usage limits; avoid unnecessary redeployments and retain existing privacy policies.


### Phase 74 — Public deployment readiness and production verification

Run **Publish public job board (opt-in)** on main with `dry_run` selected to check the configured account, token, dedicated Direct Upload project, production branch and (if enabled) employer approval configuration without uploading or building. With publishing disabled and no dry run, the workflow reports that publishing is disabled instead of silently skipping. The public deployment must not target the existing private Pages project.

Normal publishing now verifies the actual project hostname using the Cloudflare Pages project API before installing build tools or accessing Sheets. After Wrangler uploads the validated separate static build, the same workflow performs bounded, credential-free checks of the live HTML, jobs JSON, robots.txt and generated assets. The deployed files must match the build and the root must include the required security headers. A mismatch or failed readback fails the workflow; consult the summary for the verified production URL or a sanitized reason. A failed readback does not roll back an already uploaded deployment. No new secrets, paid APIs or services are needed; existing public directory/listing opt-ins still apply.

## Phases 76–83 — Public discovery and growth

The independent public board now has a simplified mobile-first search layout, a
50-entry link-only employer directory grouped by industry, official career
links, shareable current-job details, salary period/range and evidence-based
workplace, employment, skill, seniority and visa sponsorship filters. Saved
jobs, one saved search, recent job IDs and theme preferences remain entirely
in local browser storage. A browser install manifest and local icons are served;
job data is deliberately not cached for offline use. No public account, analytics,
external favicon requests, private API, or new paid services are required.

The approved export now uses version 2 with fixed technology labels, title-derived
seniority where stated, and categorical sponsorship evidence; it does not
export resume matches, personal notes, descriptions or applications. Version 1
snapshots and the empty directory placeholder remain readable. The generation
and per-row eight-hour freshness rules remain enforced. Existing successful
three-hour direct-collection publication is unchanged; the new daily public-only
health workflow checks the deployed mode, snapshot freshness and indexing state.

See [public launch and deployment checks](website/PUBLIC_LAUNCH_CHECKLIST.md).
Public directory links are not approvals to redistribute individual jobs.

### Phase 84 — Automatic public directory releases

When the existing `PUBLIC_BOARD_ENABLED=true` and
`PUBLIC_BOARD_LISTINGS_ENABLED` is unset/false, relevant production public
build-input changes merged to main trigger **Auto deploy public directory**.
Unrelated private UI, collector, README and test-only changes do not trigger
this release. The optional variable `PUBLIC_BOARD_AUTO_DEPLOY=false` disables
automatic directory releases without disabling manual publication.
The automatic caller passes only the dedicated public Cloudflare credentials,
never Sheets secrets; it shares the existing serialized publication workflow
and checks out current main after obtaining the deployment lock. Approved
listing mode still publishes through the successful three-hour collector
workflow, not the directory trigger.

Both automatic and manual production deployments run public boundary/model
tests, generate a minimal `/release.json` with the actual checkout revision,
publication mode and indexing flag, and byte-verify that marker with the
public assets. The daily public-only health workflow reports the marker's
revision and checks the configured mode. The marker is not rendered in the UI
and contains no personal information or secret. After merging Phase 84, wait
for **Auto deploy public directory** in Actions, then check
https://job-tracker-public.pages.dev/release.json and the public homepage.
No extra secrets or hosting services are required. The first deployment after
this change must succeed before the new health check can pass. Configuration
changes alone do not trigger a Git push; use the manual publication workflow
when changing publication/indexing variables.

### Phase 85 — Public employer source readiness and advisory link health

The **Public employer source review** workflow checks the current 50-directory
entries against the repository career-link catalog and identifies 41 native ATS
board candidates (counts at implementation, not permissions or vacancy counts).
Run it manually in offline mode for the source review inventory, or opt in to
one numbered live link batch; a small weekly rotation runs when public publishing
is enabled. Each pass checks at most 12 career links, 3 per host and 18 total HTTP
requests including robots.txt, follows no redirects and never changes links or
application data. No credentials, private spreadsheet reads, paid API, or
browser-side monitoring details are introduced.

Public approval entries now require a structured permission/terms review with
non-sensitive reference, actual review date and deadline (within one year), a
supported native listing prefix, distinct employer/board identity, and agreement
with the enabled registry's exact board token. CI validates the approval file
even when listing mode is off. Future/expired review dates and mismatched boards
withhold the employer at the next export, without changing private jobs. A
recorded review is not a determination of legal permission. The committed source
approval list remains empty and the existing listing opt-in is unchanged.

See [public launch and deployment checklist](website/PUBLIC_LAUNCH_CHECKLIST.md).
This is a review/reporting phase; no public UI deployment is required for the
new workflow.

### Phases 86–88 — Backup readiness, company pages and public navigation

The failed backup run [49195142091](https://github.com/saisharathch/job-tracker/actions/runs/49195142091)
stopped at configuration validation because `BACKUP_ENCRYPTION_KEY` was missing.
The backup workflow now offers a manual `configuration_only` check for the
existing secrets. It does not contact the database or upload an artifact, and
reports that no backup was made. Missing or malformed configuration still fails
scheduled and manual runs. The owner must configure the key as described in
Phase 61, securely retaining it outside GitHub, then run a real backup on main.
Never rotate an existing recovery key casually or store it in source code.

The public directory now opens first in directory-only mode and supports
browser-local saved companies, industry filtering and shareable static
`/companies/<slug>/` landing pages (50 at implementation). The pages provide
official employer links, related employers, and no claims of live vacancies.
They are generated from the checked-in public catalog, are usable without
JavaScript and have unique title and description metadata. The existing
indexing opt-in generates canonical URLs and a sitemap containing the homepage
and all company pages. Without consent, pages remain noindex and no sitemap
is deployed. The public build validates exact company page content and checks
each page during production readback. No new paid services, credentials,
public source approvals or private website changes are required.

For a local preview, build with `npm run build:public` in `website/frontend`,
then from the repository root run
`PUBLIC_BOARD_URL=https://job-tracker-public.pages.dev python -m scripts.prepare_public_metadata`.
See [public launch checklist](website/PUBLIC_LAUNCH_CHECKLIST.md).

### Phase 89 — Employer onboarding and first publication pilot

The **Public employer source review** workflow includes a separate
`review_batch` input (1–9 at launch, up to five alphabetical native board
candidates per batch). Its offline report distinguishes missing permission,
current reviews, renewal due within 30 days, expired/future reviews and
catalog conflicts. Manual runs offer a seven-day downloadable JSON draft
with **blank** evidence fields for new candidates only. The draft is not an
approval or a publishing configuration; no existing review is overwritten.

Start with `live_links=false`, `review_batch=1`. Confirm employer-specific
redistribution permission and exact enabled collector board independently.
Use only public terms URLs or non-sensitive permission reference IDs; never
commit permission correspondence, credentials or private data. Review actual
dates and complete only entries with genuine evidence. Locally validate the
completed subset (up to five new employers) before proposing a separate change:

```sh
python -m scripts.public_source_onboarding --batch 1 --draft /tmp/pilot-draft.json
python -m scripts.public_source_onboarding --proposal /tmp/reviewed-pilot.json
```

Draft output must be a new path. Proposal validation is read-only and verifies
schema, exact catalog identity, duplicates and current review dates; it cannot
establish permission, registry enablement, collection freshness or vacancies.
Do not copy the incomplete draft into the production allowlist. Propose only
reviewed additions, then follow the existing public listing launch gates.
The default directory-only deployment and empty approval configuration remain
unchanged. No new credentials, external service or hosting charge.

### Phase 90 — Optional public Google sign-in

Public accounts use the Firebase Authentication web SDK, isolated from the
private tracker. Anonymous company and job browsing, approval gates and the
existing Cloudflare Pages deployment are unchanged. Google sign-in is disabled
by default; an enabled build loads the provider SDK only after a visitor chooses
the account action or a previously signed-in tab restores its session. Google
handles the password and consent screen; the app uses Firebase's observed
identity, tab-session persistence and explicit sign-out. No passwords or
provider tokens are sent to the job tracker backend or stored by application
code. Firebase manages its own authentication session storage.

#### Owner setup (one-time, after reviewing and merging)

1. Open [Firebase Console](https://console.firebase.google.com/) and create a
   **separate public Job Tracker project**. Keep the Spark/no-cost plan, decline
   optional Analytics, and do not create Firestore, Storage or other services
   for this phase. Do not reuse the private application's Google project.
2. In Project settings, register a **web app** (Firebase Hosting is not needed).
   Copy its web configuration `projectId`, `apiKey`, and `appId`. These are
   public Firebase app identifiers, not a service-account key or OAuth secret.
   See [Firebase API key guidance](https://firebase.google.com/docs/projects/api-keys).
3. In Authentication, select Get started and enable **Google** as the only
   sign-in provider. Configure the public app display name and support email.
   Follow [Google sign-in setup](https://firebase.google.com/docs/auth/web/google-signin).
4. In Authentication → Settings → Authorized domains add the exact public
   domain `job-tracker-public.pages.dev`. Do not authorize the private
   site, arbitrary previews or localhost on the production project. Use a
   separate test project for local sign-in. The app derives the handler domain
   from the project ID (`PROJECT_ID.firebaseapp.com`).
5. In GitHub → Settings → Secrets and variables → Actions → Variables, add:
   
   | Variable | Value |
   | --- | --- |
   | `PUBLIC_BOARD_FIREBASE_PROJECT_ID` | Public Firebase project ID |
   | `PUBLIC_BOARD_FIREBASE_API_KEY` | Firebase web app API key |
   | `PUBLIC_BOARD_FIREBASE_APP_ID` | Firebase web app ID |
   | `PUBLIC_BOARD_AUTH_ENABLED` | `true` only when ready to launch |
   
   Never paste a private Google Sheets credential, Firebase admin service-account
   JSON, OAuth client secret, access token or any server credential into these
   variables. Review API restrictions using the Firebase guidance; web identifiers
   are visible in an enabled public bundle. Keep existing private secrets untouched.
6. Before enabling public registration, publish suitable privacy/account deletion
   information and finalize the support contact in the provider settings. Firebase
   stores public user accounts (including user ID and email). To fulfill deletion
   requests at this phase, the owner removes the account in Firebase Authentication
   → Users; there is no self-service account deletion UI yet.
7. Run **Publish public job board (opt-in)** manually on main, with
   `dry_run=false`. Leave the existing listings approval flags unchanged.
   Variable changes alone do not trigger a deployment. A missing/malformed
   enabled configuration fails the build rather than deploying broken sign-in.
8. On the public homepage, browse while signed out, then select **Sign in with
   Google** and **Continue with Google**. Complete the provider popup, refresh the
   same tab, sign out, and try a second test account. Test desktop and mobile with
   an allowed popup. If it is blocked or unavailable, guest browsing still works;
   the app intentionally has no cross-origin redirect fallback.
9. To roll back, set `PUBLIC_BOARD_AUTH_ENABLED=false` and republish.
   The disabled build omits the provider bundle and retains the original
   same-origin security policy. Disable the Google provider in Firebase if
   account sign-in must stop independently of the deployment; previously created
   Firebase accounts are not automatically deleted.

There is no private API access, database, server authorization, role, profile,
account-synced bookmark or application tracker in Phase 90. Saved jobs,
companies, filters and browsing history are browser-local and shared by users
of the same browser profile; they are not user-account data. Future protected
APIs must independently verify ID tokens and enforce ownership server-side.
Google social sign-in is available on Firebase's Spark plan, subject to
provider quotas and policies; there is no guaranteed unlimited free usage.

Offline tests use fake Firebase configuration and a mocked provider adapter.
Only a real deployment and a permitted Google test account can verify the
provider consent screen, domain configuration, popup behavior and actual sign-in.

### Phases 91–93 — Account experience, private dashboard and cloud workspace

The public account now appears in the main navigation as a compact sign-in
button or account menu. Google sign-in uses an accessible modal and guests
can close it and continue browsing. The existing auth opt-in remains intact.
The cloud workspace is a **separate, default-off opt-in**: with it disabled,
Google sign-in and browser-local saved items still work.

When cloud mode is enabled, a verified Firebase user has a private dashboard,
career preferences, account-owned company/job bookmarks and a manual
application tracker (Saved, Applied, Interview, Offer, Rejected, Withdrawn).
Use the dashboard's Refresh button or reopen the site on another device to read
changes. Firestore Lite deliberately uses bounded reads instead of background
listeners, with no offline persistent cache or automatic migration of guest
bookmarks. Saved job IDs still only display listings that pass existing
freshness and approval gates. Recommendations filter/sort current approved
listings using user preferences; no job publication or sponsorship claims are
created. Searches and recent browsing history remain browser-local.

#### Enable cloud workspace after merge

1. Use the **existing separate public** Firebase project for which Google login
   is already configured. Keep the Spark plan. Firebase Console → **Firestore
   Database** → Create database → Standard edition, choose the location you
   want for public user records, and start in **production/locked mode**, never
   test mode. Do not use the private tracker project. The location choice may
   be permanent.
2. In Firestore → Rules, review and publish the exact rules in
   [website/public-auth/firestore.rules](website/public-auth/firestore.rules).
   They deny anonymous and cross-account access, allow only the authenticated
   user's explicit subcollections, validate fixed fields and bound list
   queries. They grant no administrative or private tracker access. Confirm
   the rules are deployed to the correct public project's default database
   before enabling cloud mode.
3. Check the project's Firebase web API key restrictions allow Cloud Firestore
   (and keep the existing Authentication API allowances). Do not reuse server
   credentials, service accounts or secrets; the web SDK uses Firebase identity.
4. In GitHub Actions repository **Variables**, retain the Phase 90 variables
   and set `PUBLIC_BOARD_CLOUD_ENABLED=true` only after the rules are live.
   Run **Publish public job board (opt-in)** on main, dry_run=false. Keep
   listing and indexing flags unchanged. A successful build alone does not
   validate the real database rules; test the live setup with two controlled
   accounts before inviting the general public.
5. Login, open the account menu → **My dashboard**, save preferences, save a
   company in the directory, add an application, and reload. Test a second
   device/account and verify it cannot see any prior user's data. Sign out:
   guest browser bookmarks are separate and no profile/application data is
   rendered. Cloud requests are disabled for guests. In case of a rules or
   connectivity problem, cloud writes fail rather than substituting guest
   data. Refresh the workspace to reconcile after uncertain writes.
6. Update privacy and deletion information before public launch. Public
   profiles, bookmarks and application notes live in the separate Firebase
   project. Avoid sensitive personal details in notes. Account deletion
   requires deleting the user's four Firestore subcollections (Firestore
   does not cascade subcollections) and the Firebase Authentication user;
   operator-assisted deletion remains necessary for full account deletion.
7. Rollback: set `PUBLIC_BOARD_CLOUD_ENABLED=false` and republish; existing
   Firebase records remain stored until explicitly removed. To disable
   database access independently, publish deny-all Firestore rules. Google
   authentication can stay enabled.

Cloud mode currently displays up to 100 records per collection and caps
each list query at 101 (detecting overflow); the UI cap is not a global
Firestore-enforced storage quota. Concurrent edits to the same record are
last-write-wins. No automatic periodic refresh, guest-data import, alerts,
or account deletion UI is included. Spark includes a free database and
daily usage quotas; monitor usage and do not enable billing without approval.
See [Firestore quotas](https://firebase.google.com/docs/firestore/quotas).
An enabled build has a separate deferred Firestore JS budget; guest startup
remains bounded and does not fetch the provider or Firestore module.

Rules emulator tests use a demo project only (no production access):
```sh
cd website/public-auth
npm install --no-audit --no-fund
npm exec firebase -- emulators:exec --only firestore --project demo-public-workspace "npm test"
```
This requires Java and the emulator download. CI runs the rules tests.

### Phase 94 — Public employer verification pilot (operator only)

Start with ten deterministic **review candidates**, not approved employers:
batch 1: Abridge, Affirm, Airtable, Asana, Box; batch 2: Braze, Brex,
Carvana, Chime, Cloudflare. This selection reuses the existing onboarding
queue and two native adapters (Greenhouse and Ashby). It is not a ranking
of hiring availability or sponsorship likelihood.

1. After merging, open **Actions → Public employer verification pilot → Run
   workflow**, select `main`, batch 1 (then batch 2), and leave
   `live_collection` off. Inspect the summary and download the aggregate
   JSON artifact. The launch ledger has no attestations, so both batches
   should show zero eligible and zero verified publication-ready employers.
2. Review each candidate independently. Confirm that an employer-controlled
   page links to the exact candidate ATS board; record the public employer
   reference and review dates. Separately confirm that employer/provider
   terms or explicit permission actually cover automated collection for this
   bounded aggregate dry run. An accessible ATS, robots allowance, or an
   API response alone is not permission. If either review is inconclusive,
   leave it null. Do not use the private tracker credentials or registry.
3. Submit a reviewed PR updating only the relevant entries in
   `website/public-source-pilot.json`. Each entry copies the exact four
   candidate identity fields from the existing onboarding proposal and
   adds two independent reviews. For example, the intentionally incomplete
   structure for Abridge is:

   ```json
   {
     "company": "Abridge",
     "source": "ashby",
     "listing_prefix": "https://jobs.ashbyhq.com/abridge/",
     "careers_url": "https://jobs.ashbyhq.com/abridge",
     "identity_review": null,
     "collection_review": null
   }
   ```

   A completed `identity_review` has `reference` (independent public
   employer URL, not the candidate ATS URL), `reviewed_on`, `review_by`.
   A completed `collection_review` has `scope` exactly
   `aggregate_dry_run_collection`, `basis` (`published_terms` or
   `employer_permission`), `reference`, `reviewed_on`, `review_by`.
   Use ISO dates, renew within 365 days (or sooner if terms require), and
   keep both current. Use a public terms URL or a non-sensitive internal
   reference identifier for explicit permission; never commit correspondence,
   personal information, tokens, signed URLs or private documents. A
   structurally valid record is an operator attestation, not verification
   that the cited evidence is genuine or sufficient. Review and approve the
   evidence PR independently. Remove or expire evidence promptly if revoked.
4. Only once the evidence is reviewed and merged, optionally run
   `live_collection=true` for that batch. Even then, only candidates with
   both current recorded reviews and no known production identity conflict
   can make requests. The manual run is capped at 5 boards, 7 total GET
   requests (including robots), 2-second spacing, 2 MiB decoded board
   response, 128 KB robots response, and 50 sampled rows per board. No
   redirects, retry loops, individual posting fetches, authentication or
   persisted raw responses. It stops/defer hosts on access/rate limits and
   cannot confirm complete discovery. The workflow times out after five
   minutes; run only when necessary. Counts are aggregate diagnostics, not
   verified active jobs. Ashby publication dates are not treated as proof
   of original posting dates; Greenhouse update times are not used.
5. Publication is a separate decision: establish explicit redistribution
   rights under the existing `public-board-sources.json` approval review;
   confirm the exact enabled native registry and recent complete discovery
   audit; then use the existing export gates (active rows, native links,
   freshness, and other validation). This pilot does not inspect the private
   registry or audit, modify the allowlist, deploy, or publish jobs. It
   reports zero independently verified publication readiness even if a
   sample looks good. Do not infer visa sponsorship from the company or
   source, and do not claim any vacancy is verified based on this report.

Local offline command (choose a new output file; no extra dependencies):

```sh
python -m scripts.public_employer_pilot --batch 1 --report /tmp/public-employer-pilot.json
python -m unittest discover -s tests -p 'test_public*.py'
```

The workflow is manual, main-only, read-only, requires no additional
secrets or paid services, and retains aggregate JSON for seven days.
Existing hosting, authentication, private tracker, and production approval
gates are unchanged.

### Phase 95 — First employer onboarding: research and permission handoff

The operator-only research snapshot in
[`docs/public-employer-research.json`](docs/public-employer-research.json)
records official employer career pages, terms/policy references, provider
documentation, observed board discrepancies, and the limits of the evidence.
It is not an allowlist and is deliberately separate from the Phase 94 pilot
attestations. It grants no collection or redistribution permission. No
permission was obtained, no employer was contacted, and no live collection was
performed as part of this research.

On December 15, 2026, research covered all ten existing candidates. The
highest-priority discrepancies for identity reconciliation are:

- **Airtable:** an employee-tagged post on its official community links to a
  Greenhouse posting; the pilot currently names Ashby. Confirm its current
  official board and exact listing path before changing the catalog.
- **Abridge:** the employer links to the Ashby board with uppercase A;
  the catalog uses lowercase. Do not assume exact token equivalence.
- **Cloudflare:** an employer-linked legacy Greenhouse URL redirected to its
  own careers site during research. Confirm the precise configured board.
- For the other seven candidates, employer career pages were found, but the
  exact native board and permission scope remain unestablished.

The Greenhouse and Ashby API documentation describes integrations for an
organization's own careers site. Public access and technical documentation
alone do not establish that our independent service may systematically collect
or redistribute employer postings. The reviewed employer terms and policy
pages do not establish an applicable permission grant; some are product terms,
policy indexes, or dynamically rendered and incomplete. This is a conservative
operational assessment, not a legal conclusion that collection is forbidden.

**Next steps for an operator**

1. Run the existing **Public employer verification pilot** in Actions with
   `live_collection=false`, batch 1 and batch 2. The new offline summary
   shows research observations beside actual Phase 94 review status.
   Research dates older than 90 days are flagged for refresh; this is
   separate from permission review expiry.
2. Confirm source identity through an employer-controlled page linking to
   the exact native board, or obtain confirmation from the authorized
   recruiting/partnership team. Resolve any catalog drift by separate PR;
   do not silently rewrite the private tracker or allowlist.
3. Use an official employer contact or partnerships route to request
   permission. Send only after reviewing and customizing the following
   template. No messages are sent automatically.

   > Subject: Permission inquiry — independent Job Tracker career listings
   >
   > Hello recruiting/partnerships team,
   >
   > I operate Public Job Tracker, an independent job discovery website.
   > I would like to confirm your official recruitment board and ask whether
   > your organization permits (1) a small, read-only, aggregate quality
   > check using the official job-board API and (2) ongoing collection and
   > redistribution of selected job metadata, namely title, employer,
   > location, employment type, original posting date and official apply link.
   > We would direct applicants to your official website, remove closed
   > postings promptly, avoid copying descriptions and collect no applicant
   > information. Please clarify approved board/API paths, allowed fields,
   > frequency, attribution, retention, commercial-use restrictions and
   > revocation or renewal requirements. If a separate provider agreement
   > or partner program is required, please let us know.
   >
   > Thank you.

4. Review collection and redistribution separately, including provider
   requirements. Do not infer permission from a reply that only confirms
   a board identity. Store private correspondence outside the public repo;
   use only the non-sensitive reference identifiers allowed by the existing
   schema. Record current identity and collection attestations under
   Phase 94 only when evidence really supports them. Use the existing
   redistribution approval proposal and production gates independently.
5. Only run a live collection after genuine supported attestations; verify
   complete collection and original dates separately before publishing.
   Future commercialization requires reviewing whether any permission
   includes that use. No fees, new services, or credentials introduced.

Offline research report:

```sh
python -m scripts.public_employer_research --batch 1
python -m scripts.public_employer_research --batch 2
```

### Phase 96 — Collector failure isolation and private mirror recovery

On December 16, 2026, the scheduled collection runs
[49755441940](https://github.com/saisharathch/job-tracker/actions/runs/49755441940)
and [49764391355](https://github.com/saisharathch/job-tracker/actions/runs/49764391355)
recorded an empty Upgrade response and successfully wrote other employers'
observations before failing. The dependent mirror was skipped, and a separate
[production health run](https://github.com/saisharathch/job-tracker/actions/runs/49741173158)
reported no successful mirror import within eight hours.

Upgrade's [official careers page](https://www.upgrade.com/careers/) now links to
[its Ashby board](https://jobs.ashbyhq.com/upgrade). The existing legacy
Greenhouse token is therefore held for source reconciliation. This is evidence
of a possible provider migration, not a live API validation or proof that all
old jobs closed. The collector reports the held source as an error; the
onboarding and candidate probe do not retry the legacy identity automatically.
No source is disabled, no registry or posting keys are rewritten, and no
public collection or redistribution permission is inferred.

Before a separate, reviewed Upgrade registry migration, validate the proposed
Ashby token and actual production adapter against the employer-controlled link
and applicable collection terms. Reconcile retained Greenhouse requisitions,
application tracking, and posting dates using evidence; never map jobs on
title alone or use a provider change to mark old vacancies closed. Do not
simply change the `Companies` row: the source/token is part of the job key
and old-job absence is not evidence of closure.

The ATS workflow now records a small fixed snapshot state only after
all collector writes, discovery audit, checkpoints, and run log complete:

| State | Private mirror | Workflow status | Public listing export |
| --- | --- | --- | --- |
| Complete (observations, no source errors) | Eligible after downstream checks | Normal | Existing gates only |
| Partial (source errors plus real observations from a complete board) | Eligible after downstream checks | Failed (explicit degraded status) | Blocked |
| Unknown, empty, all failed, write failure, or downstream validation failed | Not eligible | Failed | Blocked |

Only a recorded partial outcome can defer its nonzero result via the
explicit workflow CLI flag. Unexpected collector failures exit nonzero
immediately; the final workflow failure step reports the partial result. A partial checkpoint authorizes only the
existing transactional private Sheets mirror if all executed downstream
steps and report checks pass. No credential, database schema, storage limit,
or snapshot validation change is introduced. Existing last-seen and closure
rules remain authoritative; mirror import time is not vacancy freshness.
Partial native ATS integrity issues are recorded as source errors. No
additional network retry loops or scheduled jobs are added.

Production health now distinguishes a failed collection run from a successful
mirror import inside it. It still fails the collection health check and only
counts actual recent successful import step evidence; skipped, failed,
cancelled, or stale imports cannot establish freshness.

After merging, inspect the next **Company boards (ATS + custom pages)** run.
If Upgrade remains held, expect an explicit collection failure, successful
private mirror only if all validation passes and the database is configured,
and skipped public publication. Inspect the mirror's **Import and validate
Sheets snapshots** step and Production health summary. Do not treat the
collector as healthy until the real source issue is resolved. For unexpected
write/validation failure, the private mirror remains blocked. The separate
manual shadow sync is unchanged.

The encrypted backup failure is unrelated: configure the existing
`BACKUP_ENCRYPTION_KEY` securely according to the backup instructions above.
This phase neither modifies secrets nor claims a backup was created.


### Phase 97 — Private ATS source migration and diagnostics (2026-12-25)

- [Upgrade careers](https://www.upgrade.com/careers/) links its main jobs button to
  [Ashby](https://jobs.ashbyhq.com/upgrade). Two regional links still point to
  Greenhouse and showed zero results at review time. The private collector
  switches an enabled exact legacy Upgrade row only after a nonempty, complete,
  correctly scoped Ashby response. A conflict, empty/partial response or network
  error retains the existing source and reports failure. No provider IDs are
  rewritten; legacy active Greenhouse records become Pending verification only
  after successful complete Ashby collection, retaining original keys, dates,
  application history and notes. New Ashby requisitions use their own keys.
  Review possible cross-provider duplicates manually: titles alone cannot establish
  equivalence. The new endpoint does not prove coverage of all regional pages.
- [Coursera's official careers portal](https://careers.coursera.com/homepage)
  links to [its jobs search](https://careers.coursera.com/jobs/search/careers).
  Its old Greenhouse API returned 404 in scheduled collection. A complete
  replacement adapter has not been verified; the old exact source is held
  and remains a reported collection error, not a successful empty board.
  Candidate catalog and expansion no longer propose the stale board.
- Public employer sources, approval gates, workflow failure reporting, credentials
  and private mirror safeguards are unchanged. After merge, inspect the run log,
  Companies row for Upgrade, legacy Pending verification records, and the mirror.
  Expect a partial/red collection while Coursera remains unresolved; do not
  enable a guessed adapter or approve public publication to make checks green.


### Phase 98 — Coursera replacement source recovery diagnostic (2026-12-25)

Official search pages [jobs/search/careers](https://careers.coursera.com/jobs/search/careers)
and [jobs/search](https://careers.coursera.com/jobs/search) currently displayed
no results in the review, although previously indexed official detail pages
exist. That is not proof that all old jobs closed or that current inventory is
empty. A publicly documented complete collection feed and robots policy were not
verified during this review.

After merging, use **Actions → Coursera source recovery → Run workflow** on
`main`. Keep `live=false` for offline tests, or set `live=true` for a bounded
read-only diagnostic (one robots policy, two fixed search pages, at most four
same-host detail pages, no redirects or credentials). It stops before collecting
if robots policy cannot be verified or specifies a traffic limit. The summary
counts candidate links and structured sample evidence; it does not report job
descriptions, write Sheets/database rows, approve a source, or claim full inventory.
An empty or inaccessible search is a reported failure, not a successful empty
board. Even a successful sample needs complete-feed and permission review before
collector migration. Phase 97's Coursera hold and all public approval gates remain.

Offline: `python -m unittest discover -s tests -p test_coursera_source_probe.py -v`.


### Phase 99 — Native employer source drift alerts (2026-12-25)

Native Greenhouse, Ashby and Lever API requests now refuse redirects rather
than silently collecting from a changed endpoint under the old key namespace.
Explicit ATS posting links identifying another board/provider are withheld;
remaining valid observations form a partial board, not proof that absent jobs
closed. A board consisting solely of conflicting records fails. Employer-hosted
URLs are not interpreted as migration proof; legitimate cross-board aliases
require manual reconciliation. Existing retries, non-native adapters, public
source approvals and private snapshot/publication gates are unchanged.

The collection workflow summary includes employer-specific source health alerts:
board not found, access denied, rate limited, provider unavailable, registration
conflict, source identity conflict and incomplete/unconfirmed collection.
These are signals requiring review, not automatic employer migrations. Only
sanitized employer labels and fixed diagnostic categories/actions are reported;
no raw response bodies, redirect locations, listing data or tokens are added to
the summary. No additional network requests or paid services are introduced.
Review the failed source and official employer careers page before changing any
configured board. The Coursera hold and its separate diagnostic remain unchanged.
