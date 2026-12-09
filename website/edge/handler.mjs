// Private Worker; invoked only through the Pages service binding.
export const REPORT_ROUTES = new Set(["insights","analytics","audit","unknown"]);
const ROUTES = new Map([
  ['/api/session','session'], ['/api/views/matches','matches'], ['/api/sync-status','sync-status'],
  ...Array.from(REPORT_ROUTES,route=>['/api/views/'+route,route])
]);
const json = (body,status=200) => Response.json(body,{status,headers:{
  'Cache-Control':'private, no-store','X-Tracker-Backend':'edge'
}});
const unavailable = () => json({detail:'Edge data unavailable; use origin'},503);

function sessionToken(request){
  const matches=(request.headers.get('cookie')||'').split(';').map(x=>x.trim()).filter(x=>x.startsWith('__Host-jt_session='));
  if(matches.length!==1)return null;
  // Python secrets.token_urlsafe(32) produces this restricted alphabet.
  const value=matches[0].slice('__Host-jt_session='.length);
  return /^[A-Za-z0-9_-]{43}$/.test(value)?value:null;
}
async function hash(value){
  const buffer=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value));
  return Array.from(new Uint8Array(buffer),x=>x.toString(16).padStart(2,'0')).join('');
}

export function recentInsights(data,now=new Date()){
  if(!data.columns.includes('posted_date'))return data;
  const today=Date.parse(now.toISOString().slice(0,10)+'T00:00:00Z');
  return {...data,rows:data.rows.filter(row=>{
    const date=row.posted_date,stamp=typeof date==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(date)?Date.parse(date+'T00:00:00Z'):NaN;
    return Number.isFinite(stamp)&&date.slice(0,4)!=='0000'&&new Date(stamp).toISOString().slice(0,10)===date&&stamp<=today&&today-stamp<30*86400000&&!['closed','excluded'].includes(String(row.verification_status||row.status||'').trim().toLowerCase());
  })};
}
export async function handle(request,env,read){
  const url=new URL(request.url);
  if(request.method!=='GET'||request.headers.has('authorization'))return unavailable();
  const clientId=env.GOOGLE_CLIENT_ID?.trim();
  const allowed=String(env.ALLOWED_EMAILS||'').split(',').map(x=>x.trim().toLowerCase()).filter(Boolean);
  if(!clientId||!allowed.length)return unavailable();
  if(url.pathname==='/api/config'&&!url.search)return json({google_client_id:clientId});
  const route=ROUTES.get(url.pathname);
  const report=route==='matches'||REPORT_ROUTES.has(route);
  // Explicit reload must reach the authoritative source, not an older mirror.
  if(!route||url.search)return unavailable();
  const token=sessionToken(request);
  if(!token)return json({detail:'Sign in required'},401);
  try{
    const result=await read(await hash(token),route,allowed);
    if(result?.status===401)return json({detail:'Session expired'},401);
    if(result?.status===403)return json({detail:'Account not authorized'},403);
    if(result?.status!==200||!result.data||typeof result.data!=='object')return unavailable();
    if(route==='session'&&typeof result.data.email!=='string')return unavailable();
    if(report&&(!Array.isArray(result.data.columns)||!Array.isArray(result.data.rows)))return unavailable();
    return json(route==='insights'?recentInsights(result.data):result.data);
  }catch{
    // No database error, cookie, email, SQL or other private details are logged.
    return unavailable();
  }
}

