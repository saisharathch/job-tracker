# Website Phase 12 — Advanced cache and request deduplication

No new infrastructure, secrets, external cache or paid service.

- Authenticated read-only page data is held in browser memory for 30 seconds (up to 24 page keys); recent data can remain visible during a refresh for up to 60 seconds. Identical pending GETs share one request. Up to six pending requests are kept, with the oldest aborted when the limit is exceeded. No private data enters localStorage, service-worker or shared edge caches.
- Applications, Application Board and Saved Jobs never use completed browser or backend cache entries. Successful edits, logout and rejected authentication clear browser memory and abort outstanding requests. Newly observed database sync timestamps also invalidate browser entries and reload the visible view when not editing.
- Browse Jobs builds a search index and global facets once per cached result. Up to eight filter/sort combinations share ordered row references across pagination; all permissions and existing eligibility rules still apply.
- The server retains the 60-second response lifetime and rejects date-sensitive cache entries from a prior UTC day. The explicit Reload button requests a fresh backend read; this still uses the current valid PostgreSQL snapshot or the existing Sheets fallback, not a new employer crawl.
- Authenticated API responses remain private, no-store. The X-Tracker-Cache response header shows hit, miss or bypass for data routes.

## Verify

Run Python regression tests as usual and run `npm test` in website/frontend (Node 22+). After merge, open Browse Jobs and move between two pages, then revisit within 30 seconds: a fresh page should not issue another data request. Reload should issue a request with refresh=true and X-Tracker-Cache: bypass. Check Saved Jobs and Applications always fetch again, make an edit and verify other views reload, then sign out. Production latency depends on hosting, traffic and cold starts.
