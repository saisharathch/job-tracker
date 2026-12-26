# Public board launch and deployment checklist

## Deploy the public directory (free)

1. Merge the release PR after CI passes. Keep the existing private Pages project
   and Render service unchanged. Relevant public build-input changes now trigger
   **Auto deploy public directory** on main when directory mode is enabled.
   The existing shared deployment lock serializes automatic and manual
   publication; the automatic workflow checks out current main after the lock.
   It has no Sheets credentials and does not run a live collector. For manual-only
   publication set the optional repository variable `PUBLIC_BOARD_AUTO_DEPLOY=false`.
   In approved listing mode the successful collector publishes instead.
2. Keep `PUBLIC_BOARD_ENABLED=true` and `PUBLIC_BOARD_LISTINGS_ENABLED=false`
   until employer-source redistribution review is complete. No additional secrets
   are needed; use the existing dedicated public Pages token and account ID.
3. In Actions, wait for **Auto deploy public directory** to finish after the
   qualifying merge. Confirm **Verify production public website** succeeded.
   To initialize, recover, or publish after changing variables, run **Publish
   public job board (opt-in)** on main with `dry_run` checked, then run it again
   with `dry_run` unchecked when readiness succeeds. Configuration changes alone
   do not trigger an automatic release.
4. Open https://job-tracker-public.pages.dev/ in a signed-out or incognito browser.
   Verify a responsive homepage, company directory with industry selector and 50
   employer links, clickable career pages, dark/light mode and no login screen.
   Verify /jobs.json remains an empty catalog in directory-only mode. Open
   [/release.json](https://job-tracker-public.pages.dev/release.json) and compare
   the revision against the deployed workflow checkout; the marker also reports
   directory/listings and indexing mode. It is verified after upload and never
   displayed in the public UI.
5. Run **Public job board health** on main. Its daily schedule thereafter checks the
   public homepage, public snapshot and release marker only, no private API or Render.
   The first Phase 84 release must succeed before this updated health check passes. If the
   project's verified hostname differs, set `PUBLIC_BOARD_HEALTH_URL` to that
   dedicated public Pages origin. The workflow rejects private project hostnames.
6. Open the private workspace separately and verify authentication and applications.
   The public build does not contain private UI or private service credentials.

## Enable approved individual listings

The committed `website/public-board-sources.json` intentionally remains
`{"sources":[]}`. A company directory link, publicly readable vacancy or ATS
endpoint does not by itself establish permission to redistribute job data.
Run **Public employer source review** in GitHub Actions to get the directory
inventory and exact native-board candidate prefixes (no private Sheets access).
For each employer, independently verify genuine permission or applicable
redistribution terms, employer identity, the enabled Companies registry adapter
and exact board token. Record the evidence basis, non-sensitive reference,
review date and next review deadline. Do not put private correspondence,
credentials or contact information in the committed config. Use this
*illustrative schema only*, not a real approval:

```json
{
  "sources": [{
    "company": "REVIEWED_EMPLOYER_NAME",
    "source": "greenhouse",
    "listing_prefix": "https://job-boards.greenhouse.io/REVIEWED_BOARD/jobs/",
    "careers_url": "https://REVIEWED_EMPLOYER.example/careers",
    "review": {
      "basis": "employer_permission",
      "reference": "REPLACE_WITH_NON_SENSITIVE_REFERENCE",
      "reviewed_on": "YYYY-MM-DD",
      "review_by": "YYYY-MM-DD"
    }
  }]
}
```

Start with a small number of verified native direct-board sources. Do not add
unapproved employers or use the synthetic example above. For published terms,
use `basis: "published_terms"` and a public HTTPS terms URL as `reference`.
For direct employer permission, use a non-sensitive opaque reference or public
HTTPS reference. Use actual ISO dates; `review_by` must be within 365 days of
`reviewed_on`. Future or expired reviews and prefixes for the wrong registry
board are withheld at the next export. Duplicate employer/board approvals,
unsupported adapter prefixes and malformed reviews fail validation in CI.
A current recorded review is not itself proof of permission or current
collection; the owner must make that determination. Follow
[Phase 75 evidence rules](PUBLIC_DATA_QUALITY.md). Indexed/custom/Workday
sources (including Walmart) remain link-only in the public directory.
After the approved config is merged, set `PUBLIC_BOARD_LISTINGS_ENABLED=true`.
Run **Company boards (ATS + custom pages)** on main and wait for its successful
public publication job. Inspect **Public listing quality** for the count of
approved employers, complete collection runs and eligible rows. A complete but
empty source produces no listing, and the board never shows data older than the
freshness window. Public listing mode uses the existing Sheets credentials
server-side in Actions only.

With approved jobs visible, verify keyword search (including known technology
labels), combined date/company/workplace/type/skill/level filters, disclosed
salary and upper range overlap in the selected USD pay period, and stated
sponsorship. Unknown workplace, pay period, seniority and sponsorship are not
treated as positive evidence. Open a job title for details, copy its share
link, paste in a fresh browser, and use the official listing link. Save a job
and a search, refresh, and verify they remain in that browser. Recently viewed
IDs can be cleared. Old or missing jobs must not show in saved, recent or
shared details. No resume match score or full job description is published.

## Search indexing (optional)

After reviewing the live public directory and deciding that it should be
discoverable, set repository variable `PUBLIC_BOARD_INDEXING_ENABLED=true`
and publish again. The production build then sets matching canonical URL,
robots directives, homepage and company-page sitemap and social title/description. Open
/robots.txt and /sitemap.xml and verify the dedicated public Pages URL.
Add the public URL to Google Search Console separately if desired. Do not
enable indexing for the private workspace. Removing the flag and redeploying
restores noindex and robots disallow; this does not guarantee immediate removal
from existing indexes.

Individual job share links are client-side and freshness-gated. We deliberately
do not create indexable JobPosting detail pages or schema without complete
approved job descriptions, posting eligibility and lifecycle data. The public
directory uses text initials rather than external company logos to keep
the browser's network same-origin; company links originate from the existing
repository catalog and are not proof of live coverage for every employer.
Installability depends on browser support; the app does not provide offline
job browsing, and no service worker caches job listings.

## Rollback and monitoring

Revert the release via a new main commit or rerun the directory-only deployment
if needed; automatic releases use current main, not old GitHub run revisions.
A failed deployment readback is reported in Actions but does not automatically
roll back the uploaded release. Inspect public health failures and the latest
successful collector/publish run, not just the homepage. The existing periodic
collector and Cloudflare Pages plans have usage limits; avoid unnecessary
deployments. No new recurring paid service or database is introduced.

## Public career link audit

**Public employer source review** runs weekly when public publishing is enabled.
It first checks all directory entries against the existing career-link catalog
and lists native-board candidates requiring permission review. Its optional
live pass checks one deterministic rotating batch with at most 12 career links,
3 per host and 18 total HTTP requests including robots.txt. No redirects are
followed. On a manual run select `live_links=false` for offline-only review,
or `live_links=true` and `batch=0` for rotation; select a numbered batch to
review a specific group. Inspect the Actions summary for the current number
of batches and statuses. An HTTP 200 is reachability only; 404/410, redirects,
robots restrictions and blocked/transient responses require review and never
automatically change a company URL or remove it. Review results stay in Actions,
not the public UI. There are no API tokens, private spreadsheet reads, or new
hosting charges.

## Company pages (Phases 87–88)

After a successful release, open `/companies/walmart/` directly, follow its
official employer link, and navigate via the related-employer and industry links.
Use the directory's bookmark button and Saved companies filter; refresh to
confirm persistence in that browser. Copy any company page URL from the address
bar to share it. No account or external storage is used. Company pages are
link-only and do not assert current vacancies. In indexing mode the sitemap has
51 URLs (homepage plus 50 employers); in default noindex mode no sitemap is
published. Search-engine inclusion is not guaranteed. Do not enable private
website indexing or individual job publication without existing approvals.

## Employer onboarding pilot (Phase 89)

- Run **Public employer source review** on main with `live_links=false` and
  `review_batch=1` (distinct from the link-health batch).
- Inspect the queue and optionally download the incomplete proposal artifact.
  At launch there are nine alphabetical batches of up to five candidates.
- Independently confirm employer-specific permission and the exact active board
  in the collector registry. Reachable career pages and public ATS endpoints
  alone are not permission to redistribute.
- Complete only entries actually reviewed, using non-sensitive references and
  actual dates. Validate with `python -m scripts.public_source_onboarding
  --proposal path/to/reviewed-pilot.json`. Validation does not change production.
- Propose additions to the allowlist in a separate reviewed PR; do not overwrite
  existing entries or copy blank drafts. Leave listing mode off until the existing
  source, collection freshness, privacy, and launch gates pass.
- Review renewals (reported within 30 days of expiry) and investigate identity
  conflicts before enabling new sources. Do not use the workflow as proof of
  permission or of live vacancies.

## Public accounts (Phase 90, optional)

- Keep `PUBLIC_BOARD_AUTH_ENABLED` unset/false until the separate public
  Firebase project, Google provider and exact public authorized domain are ready.
  Follow the Phase 90 README setup; do not reuse private credentials.
- Publish with the existing directory/listing approval settings unchanged.
  Check the public homepage and static company pages as a guest.
- Verify Google popup sign-in with a test account, refresh the same tab, sign
  out, then sign in as a second account. Confirm no private site access and
  distinguish browser-local bookmarks from future account-owned data.
- Test a blocked popup and unavailable provider; anonymous directory/search
  must remain usable. Verify actual Firebase consent, domain, quota and privacy
  configuration separately from synthetic CI.
- Confirm support and deletion procedures before inviting the general public.
  No new database, paid hosting or admin credential is required.
- Rollback: unset/disable auth and republish; disabling the provider in Firebase
  is a separate operator action. Do not alter public listing gates.

## Cloud workspace (Phases 91–93, optional)

- Keep PUBLIC_BOARD_CLOUD_ENABLED false/unset while setting up Firestore.
- Create Standard Firestore in the separate public Firebase project on Spark,
  in locked/production mode; publish the reviewed public-auth/firestore.rules.
- Enable cloud mode and manually republish only after verifying the database
  and rules. Validate ownership with two controlled accounts and guest browsing.
- Test saved company/job IDs, profile preferences, app CRUD, reload and refresh
  on another device. Existing stale listing and source approval gates remain.
- Check quotas, privacy and account deletion procedures; no guest import or
  real-time background listeners. Disable cloud mode and redeploy for rollback.


### Phase 100 — First employer permission outreach and public inventory transparency

- Run **Public employer verification pilot** on main with live_collection=false.
  The summary includes at most five prioritized draft permission requests based
  on the recorded pilot evidence. Review the drafts, locate appropriate contacts
  through the linked official employer references, and send only if appropriate.
  The script never sends messages, assumes a contact address, approves a source
  or changes configuration. Collection-only and publication permission are
  separate scopes. Conflicting source identities require reconciliation first.
- The company directory now explains whether published individual listings are
  unavailable, not yet published, empty, or currently available. Counts come
  only from fresh public snapshot rows; they never imply an employer has no vacancies.
- After the public deployment, verify the availability notice, company search,
  bookmarks, anonymous browsing and job listing tabs. No publication gates or
  private tracker credentials are changed.
