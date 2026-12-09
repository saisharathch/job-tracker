const BACKEND = "https://private-job-tracker.onrender.com";
export async function onRequest({request}) {
  const url = new URL(request.url);
  if (!url.pathname.startsWith("/api/")) return new Response("Not found", {status:404});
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
    return response;
  } catch {
    return Response.json({detail:"Backend temporarily unavailable"},{status:503,headers:{"Cache-Control":"private, no-store","Retry-After":"5"}});
  }
}
