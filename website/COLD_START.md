# Free-hosting cold starts

Use **https://job-tracker-ekl.pages.dev/** as the website/bookmark. The Cloudflare Pages frontend is served independently of Render. The onrender.com hostname is the API origin, not the recommended website entry point. Render may display its own loading page before the Python process is running, so there is no application-level redirect or CSS fix that can intercept a direct visit to that hostname while asleep.

## Cloudflare Pages settings

Deploy the Git repository on the main branch with root directory `website/frontend`, build command `npm ci && npm run build` (or `npm install && npm run build`), output directory `dist`. Pages Functions must be deployed from `website/frontend/functions`. The function proxies /api/* to Render on the server side, preserving same-origin cookies and Origin, rejecting HTML and redirects as temporary JSON errors. Do not configure a browser redirect to the Render service. Ensure the Cloudflare URL is an authorized Google OAuth JavaScript origin.

## Startup behavior

- Static HTML presents a branded loading panel before the React JavaScript loads.
- The startup session check retries transient errors, non-JSON responses, malformed success responses and network timeouts, using a bounded backoff (maximum two minutes, 12 attempts; per-call timeout 15 seconds). Authentication is never bypassed. Real JSON 401 and 403 responses stop retries.
- If attempts are exhausted, the user can click Try again. No misleading missing-client-ID screen is shown merely because Render is asleep.
- The API proxy asks for JSON and converts unexpected HTML/redirect responses to temporary JSON 503 responses with no-store and Retry-After. Writes are not automatically retried.
- No scheduled pings or always-on service. The first authenticated data request can still be delayed by Render's free-tier cold start. The static frontend does not expose private cached records.

## Validate on deployment

1. Use the Pages URL (not the Render URL) after the backend has naturally been idle.
2. Confirm Job Tracker branding appears immediately, then the sign-in button or restored workspace appears after the backend is ready.
3. Verify /api/session returns JSON or a JSON 503 during a cold start, never Render HTML; do not send credentials to diagnostic tools.
4. If the branded loading screen remains for an extended period, use Try again; verify Render deployment logs and Cloudflare Pages deployment settings rather than enabling periodic keepalive pings.
