# Website Phase 12 — Advanced cache and request deduplication

No new infrastructure, secrets, external cache or paid service.

- Authenticated read-only page data is held in browser memory for 30 seconds (up to 24 page keys); recent data can remain visible during a refresh for up to 60 seconds. Identical pending GETs share one request. Up to six pending requests are kept, with the oldest aborted when the limit is exceeded. No private data enters localStorage, service-worker or shared edge caches.
- Applications, Application Board and Saved Jobs never use completed browser or backend cache entries. Successful edits, logout and rejected authentication clear browser memory and abort outstanding requests. Newly observed database sync timestamps also invalidate browser entries and reload the visible view when not editing.
- Browse Jobs builds a search index and global facets once per cached result. Up to eight filter/sort combinations share ordered row references across pagination; all permissions and existing eligibility rules still apply.
- The server retains the 60-second response lifetime and rejects date-sensitive cache entries from a prior UTC day. The explicit Reload button requests a fresh backend read; this still uses the current valid PostgreSQL snapshot or the existing Sheets fallback, not a new employer crawl.
- Authenticated API responses remain private, no-store. The X-Tracker-Cache response header shows hit, miss or bypass for data routes.

## Verify

Run Python regression tests as usual and run `npm test` in website/frontend (Node 22+). After merge, open Browse Jobs and move between two pages, then revisit within 30 seconds: a fresh page should not issue another data request. Reload should issue a request with refresh=true and X-Tracker-Cache: bypass. Check Saved Jobs and Applications always fetch again, make an edit and verify other views reload, then sign out. Production latency depends on hosting, traffic and cold starts.

## Phase 13 — Performance regression budgets and diagnostics

The existing Website validation workflow runs the offline 5,000-job benchmark through unittest. It checks a 20-row page, first two pages' ordering, a maximum 250 KB uncompressed JSON page and at most 5% of the full fixture payload, one source read across warm pages/searches, bounded query cache, explicit refresh and non-cached Saved Jobs. These are deterministic budgets, not claims about production latency. Median/p95/max CPU/handler timings are informational to avoid unstable CI failures on shared runners.

Run locally (after installing website/requirements.txt):

```sh
python -m website.benchmark --synthetic
python -m unittest discover -s website/tests -v
```

For real data, use GitHub Actions → **Website performance benchmark** → Run workflow manually (existing secrets; no new secrets). It compares valid PostgreSQL snapshots with Sheets, reports Browse parity counts, cold/warm 20-row page latency, uncompressed JSON bytes and uncached Saved Jobs. It does not start another crawl, write records, launch a monitoring server or keep Render awake. Live benchmark results include no records, URLs, search terms or credentials. Mirror unavailable means a database comparison is not valid.

### Diagnose website loading

1. Sign in and open Developer Tools → Network → Fetch/XHR. Load Browse Jobs, change pages, then press Reload. Select an actual API response (a browser memory cache hit has no request).
2. Inspect **Server-Timing** in response headers: app = server processing; auth = session validation; db = database reads (including authorization when applicable); sheets = data fetch including connection; filter = eligibility evaluation; page = query filtering/sorting and pagination. Stages are not additive because auth can include db. Missing stages mean that work was not run/instrumented. The proxy preserves the header.
3. Compare **X-Tracker-Cache** (hit/miss/bypass), response size and browser network timing. Slow app time with large sheets time points to Sheets; large db/auth time points to database or authentication; large page/filter time points to CPU. Browser latency includes network, cold starts, proxy and rendering not included in app time.
4. Existing Render logs record API requests taking at least one second, using route templates and cache state; no search terms or private records are added by this instrumentation.

No additional paid services, continuous probes or scheduled traffic. Actual browser latency still depends on Render cold starts, user network, database and Google Sheets services.
