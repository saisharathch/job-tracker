const BACKEND = "https://private-job-tracker.onrender.com";
const EDGE_PATHS = new Set(["/api/session","/api/config","/api/views/matches","/api/sync-status",
  "/api/views/insights","/api/views/analytics","/api/views/audit","/api/views/unknown"]);
export async function onRequest({request,env={}}) {
  const url = new URL(request.url);
  if (!url.pathname.startsWith("/api/")) return new Response("Not found", {status:404});
  // Opt-in only. The edge Worker is private and reads only existing sessions
  // and complete snapshots. Fall back on unavailability, never replay writes.
  if (env.EDGE_READS_ENABLED==="true" && env.EDGE_READS && request.method==="GET" &&
      !request.headers.has("authorization") && !url.search && EDGE_PATHS.has(url.pathname)) {
    try {
      const edge=await env.EDGE_READS.fetch(request);
      const type=edge.headers.get("content-type")||"";
      if ([200,401,403].includes(edge.status) && /^application\/(?:[\w.+-]+\+)?json(?:\s*;|\s*$)/i.test(type)) {
        const response=new Response(edge.body,edge);
        response.headers.set("Cache-Control","private, no-store");
        response.headers.set("X-Tracker-Backend","edge");
        return response;
      }
      await edge.body?.cancel().catch(()=>{});
    } catch {/* Render remains the origin fallback. */}
  }
  const headers = new Headers(request.headers);
  for (const name of ["host","connection","content-length","cf-connecting-ip","x-forwarded-for"]) headers.delete(name);
  headers.set("Accept", "application/json");
  // Preserve the browser Origin and cookie; never rewrite an untrusted Origin.
  const target = new URL(BACKEND);
  target.pathname = url.pathname;
  target.search = url.search;
  try {
    const upstream = await fetch(target, {
      method:request.method, headers, redirect:"manual",
      body:["GET","HEAD"].includes(request.method)?undefined:request.body
    });
    const type = upstream.headers.get("content-type") || "";
    if ((upstream.status >= 300 && upstream.status < 400) || (!/^application\/(?:[\w.+-]+\+)?json(?:\s*;|\s*$)/i.test(type) && upstream.status !== 204)) {
      await upstream.body?.cancel().catch(()=>{});
      return Response.json({detail:"Backend is starting or temporarily unavailable"},{status:503,headers:{"Cache-Control":"private, no-store","Retry-After":"5"}});
    }
    const response = new Response(upstream.body, upstream);
    response.headers.set("Cache-Control","private, no-store");
    response.headers.set("X-Tracker-Backend","render");
    return response;
  } catch {
    return Response.json({detail:"Backend temporarily unavailable"},{status:503,headers:{"Cache-Control":"private, no-store","Retry-After":"5"}});
  }
}
