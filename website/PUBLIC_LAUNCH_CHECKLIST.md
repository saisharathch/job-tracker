# Public board launch and deployment checklist

## Deploy the public directory (free)

1. Merge the release PR after CI passes. Keep the existing private Pages project
   and Render service unchanged.
2. Keep `PUBLIC_BOARD_ENABLED=true` and `PUBLIC_BOARD_LISTINGS_ENABLED=false`
   until employer-source redistribution review is complete. No additional secrets
   are needed; use the existing dedicated public Pages token and account ID.
3. In Actions, run **Publish public job board (opt-in)** on main with `dry_run`
   checked. When readiness succeeds, run it again with `dry_run` unchecked.
   Confirm the final **Verify production public website** step succeeded.
4. Open https://job-tracker-public.pages.dev/ in a signed-out or incognito browser.
   Verify a responsive homepage, company directory with industry selector and 50
   employer links, clickable career pages, dark/light mode and no login screen.
   Verify /jobs.json remains an empty catalog in directory-only mode.
5. Run **Public job board health** on main. Its daily schedule thereafter checks the
   public homepage and public snapshot only, no private API or Render. If the
   project's verified hostname differs, set `PUBLIC_BOARD_HEALTH_URL` to that
   dedicated public Pages origin. The workflow rejects private project hostnames.
6. Open the private workspace separately and verify authentication and applications.
   The public build does not contain private UI or private service credentials.

## Enable approved individual listings

The committed `website/public-board-sources.json` intentionally remains
`{"sources":[]}`. A company directory link, publicly readable vacancy or ATS
endpoint does not by itself establish permission to redistribute job data.
For each employer, record a genuine approval or applicable redistribution terms
in the source entry's `review` field, confirm the enabled Companies registry
adapter and exact board token, and review employer identity, listing prefix
and career link. Use this *illustrative schema only*, not a real approval:

```json
{
  "sources": [{
    "company": "REVIEWED_EMPLOYER_NAME",
    "source": "greenhouse",
    "listing_prefix": "https://job-boards.greenhouse.io/REVIEWED_BOARD/jobs/",
    "careers_url": "https://REVIEWED_EMPLOYER.example/careers",
    "review": "Document the actual permission/terms and review date here."
  }]
}
```

Start with a small number of verified native direct-board sources. Do not add
unapproved employers or use the synthetic example above. Follow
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
robots directives, homepage sitemap and social title/description. Open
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

Revert the release or rerun the directory-only deployment if needed.
A failed deployment readback is reported in Actions but does not automatically
roll back the uploaded release. Inspect public health failures and the latest
successful collector/publish run, not just the homepage. The existing periodic
collector and Cloudflare Pages plans have usage limits; avoid unnecessary
deployments. No new recurring paid service or database is introduced.
