# Phase 19 — opt-in serverless startup reads

This is an optional migration, not a production deployment. The current Pages
proxy continues using Render unless all steps below are completed. Keep all
plans on Free; don't enable paid Workers or a new database.

## What moves

- Existing signed-in session lookup, public Google client config, default Top
  Matches (including manual reload), and sync status run on a private Cloudflare
  Worker connected to the existing Supabase database through Hyperdrive.
- Login, logout, edits, saved jobs, applications, browse, and other mutable or unsupported views remain
  on Render. Incomplete/stale/oversized/missing matches fall back to Render;
  UTC day rollover also falls back until the next successful import.
- Supabase shadow sync builds a bounded (256 KiB) singleton from the same
  eligibility code as Render, in the same transaction as the validated import.
  Website writes already invalidate the snapshot generation before editing.
- No new schedules, keepalive requests, public database access, or browser
  storage. HTTP responses are private/no-store. **Disable Hyperdrive query
  caching** so session revocation, generation invalidation, and data freshness
  are checked on every request.
- Edge sync status has no Render process-local counters: recent_api is null.
  The Render data endpoint still exposes its original metrics.

## Setup (after merging)

1. In your existing Supabase SQL Editor, run `database/edge_reads.sql`
   (after the existing schema.sql). The new role starts NOLOGIN with no table
   grants. Give it LOGIN and a unique generated password through the SQL Editor
   (`alter role tracker_edge_reader login password 'YOUR_GENERATED_PASSWORD';`).
   Do not paste that password into GitHub, ChatGPT, or browser code. Keep it in
   the database/Hyperdrive configuration only. Never use the postgres owner or
   service-role key for this binding.
2. In GitHub Actions run **Supabase shadow sync** once after ATS data has been
   updated. Check the run's success. This publishes the edge snapshot when
   Top Matches fits the bound.
3. In Cloudflare Workers & Pages create a Hyperdrive configuration using the
   existing Supabase database connection details and the restricted
   tracker_edge_reader role. Follow the Supabase-specific Cloudflare guide:
   https://developers.cloudflare.com/hyperdrive/examples/connect-to-postgres/postgres-database-providers/supabase/
   Use TLS; choose the **cache-disabled** option. Do not select a paid plan.
   Verify connection succeeds. Do not enable the public Supabase REST schema.
4. In a local checkout, enter `website/edge`, copy
   `wrangler.example.toml` to `wrangler.toml`, replace the binding ID with
   the new Hyperdrive ID, then run `npm install` and `npx wrangler deploy`.
   Keep workers.dev and preview URLs disabled (no public route). Add
   GOOGLE_CLIENT_ID and ALLOWED_EMAILS to the Worker as environment secrets
   or variables (same exact values as Render). Use `npx wrangler secret put
   GOOGLE_CLIENT_ID` and `npx wrangler secret put ALLOWED_EMAILS` to avoid
   putting values in the repo. The Worker refuses to serve if either is missing.
   Do not commit the generated wrangler.toml.
5. Pages project settings > Bindings > Add > Service binding. Name:
   `EDGE_READS`, service: `job-tracker-edge`. In production environment
   variables set `EDGE_READS_ENABLED=true`. Redeploy Pages. Don't set it on
   preview deployments unless deliberately testing.
6. Open https://job-tracker-ekl.pages.dev/ while signed in. Network inspector:
   `GET /api/session`, `/api/views/matches`, `/api/sync-status` should have
   response header `X-Tracker-Backend: edge` when data is fresh. A Render
   fallback has `X-Tracker-Backend: render` on JSON responses. Verify
   Top Matches agrees with Render, then test logout (session must become
   unauthorized) and signed-in application editing (Render path). Test
   reopening after Render has idled. You may see a brief network delay.

## Security and rollback

The role is only granted execution of the fixed SECURITY DEFINER function;
it cannot enumerate private sessions or read/write tables. The function checks
the SHA-256 hash of the same existing session cookie and expiry, the allowlist,
and the generation in one database statement. The Worker is reachable only
via the Cloudflare service binding; it is not a public HTTP service.

**When changing the allowlist or Google client ID: disable EDGE_READS_ENABLED
first, redeploy Pages, update both Render and Worker, then re-enable.** This
avoids stale configuration authorizing a revoked account. If the database or
edge service is degraded, set EDGE_READS_ENABLED=false and redeploy; no data
migration or rollback is needed. If retiring the service, disable the binding
first, then revoke login for the dedicated role.

Hyperdrive's Free plan currently permits 100,000 database queries/day; Workers
also has its own compute/request limits. No paid plan is necessary for the
pilot. Monitor existing Cloudflare/Supabase quotas; free limits and availability
are not latency guarantees. See https://developers.cloudflare.com/hyperdrive/platform/pricing/.
 
## Phase 20 — read-only report expansion

Run `database/edge_reports.sql` after `edge_reads.sql`, then redeploy the
private Worker and Pages. No new table, secret, schedule, or paid plan is
needed. The four additional routes (Job Insights, Application Analytics,
Discovery Audit, Unknown Dates) read the existing complete recent generation,
bounded to 2,000 rows and 256 KiB of input/output. Missing, malformed, stale or
oversized reports fall back to Render. An older Worker or database also falls
back without dismissing the current session. Application Tracker, Saved,
Browse, Follow-ups, Daily Digest, and all writes remain on Render.

The website now shows the latest snapshot state and the backend of the last
data response; the status poll reuses the existing request. The logo catalog
covers the repository-defined employer entries and tries a second public favicon
provider before displaying initials. It never derives images from job URLs or
sends private listing details to an image provider. Logos on employers added
only in the spreadsheet may still show initials until their public domain is
added to the catalog; an unavailable public favicon also falls back to initials.
