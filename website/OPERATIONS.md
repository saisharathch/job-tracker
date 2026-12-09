# Phase 18 — free-tier reliability and operations

No extra hosting, scheduler, external monitoring service, keepalive or dependency
is required. The existing sync workflow and existing authenticated status request
provide the signals below. Render free instances may still sleep when idle;
use the Cloudflare Pages website URL for the frontend.

## Validate after merge

1. In GitHub Actions, open **Supabase shadow sync**. Run it manually only when
   needed or wait for its existing trigger after the ATS workflow succeeds.
2. Open the run's Summary. A successful transaction reports snapshot counts,
   changed/reused snapshots, source payload size against the 200 MiB guard,
   database size **before** import against the 300 MiB guard, and elapsed time.
   A failed run provides a troubleshooting summary and remains failed.
3. Sign in to the Cloudflare Pages Job Tracker. On that same origin, open
   `/api/sync-status` in another tab. The route requires an authorized session,
   is never shared-cacheable and does not reveal credentials or job records.
   It retains the existing timestamp/count fields for older clients.
4. Inspect `mirror_status`:
   - `current`: complete generation less than four hours old.
   - `aging`: complete generation four to eight hours old.
   - `stale`: at least eight hours old; mirror reads fall back to Sheets.
   - `invalidated`: generation incomplete or temporarily disabled (for
     example, after an edit); browse reads require a complete generation.
   - `no_snapshot`: no successful import recorded.
   - `not_configured`: database URL not set.
   - `unavailable`: database status could not be read.
5. `recent_api` aggregates normal data API traffic in minute buckets from the
   current backend process, for up to the most recent 15 minutes. It counts
   successful responses and 5xx failures, and flags requests taking at least
   one second. Counts reset when Render restarts; zero requests means no
   observed traffic, not proof of availability. No search text or row data
   is recorded, and there are no additional probes.
6. If freshness is stale or invalidated, check the ATS workflow and run
   Supabase shadow sync once after the upstream Sheets updates complete. Do
   not repeatedly retry a storage guard or credential failure.

The public `/api/health` remains dependency-free liveness only. The mirror
timestamp describes the latest successful import, not when an employer
published a listing. Individual report reads may fall back to Sheets even
when the overall generation is current. Website requests still require
authorization and may fail if session storage itself is unavailable.
