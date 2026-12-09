// A bounded, cancellable startup probe. Never retry a mutation.
export type StartupResult =
 | {kind:'ready';email:string}
 | {kind:'sign-in'|'forbidden'|'unavailable'|'cancelled'};
const retryable=new Set([408,425,429,500,502,503,504,520,521,522,523,524]);
export const isJson=(type:string|null)=>Boolean(type&&/^application\/(?:[\w.+-]+\+)?json(?:\s*;|\s*$)/i.test(type));
const pause=(ms:number,signal:AbortSignal)=>new Promise<void>(resolve=>{
 if(signal.aborted){resolve();return}
 const finish=()=>{clearTimeout(timer);signal.removeEventListener('abort',finish);resolve()};
 const timer=setTimeout(finish,ms);signal.addEventListener('abort',finish,{once:true});
});
type Options={signal:AbortSignal;onAttempt?:(n:number)=>void;fetcher?:typeof fetch;wait?:typeof pause;timeoutMs?:number;budgetMs?:number;now?:()=>number};
export async function restoreSession({signal,onAttempt,fetcher=fetch,wait=pause,timeoutMs=15000,budgetMs=120000,now=()=>Date.now()}:Options):Promise<StartupResult>{
 const deadline=now()+budgetMs;
 for(let attempt=0;attempt<12&&!signal.aborted&&now()<deadline;attempt++){
  onAttempt?.(attempt);
  const controller=new AbortController();
  const cancel=()=>controller.abort();
  signal.addEventListener('abort',cancel,{once:true});
  const timer=setTimeout(cancel,Math.min(timeoutMs,Math.max(1,deadline-now())));
  try{
   const r=await fetcher('/api/session',{cache:'no-store',credentials:'same-origin',headers:{Accept:'application/json'},signal:controller.signal,redirect:'error'});
   if(signal.aborted)return {kind:'cancelled'};
   if(isJson(r.headers.get('content-type'))){
    if(r.status===401)return {kind:'sign-in'};
    if(r.status===403)return {kind:'forbidden'};
    if(r.ok){
     const body=await r.json();
     if(typeof body?.email==='string'&&body.email.trim())return {kind:'ready',email:body.email};
    }else if(!retryable.has(r.status))return {kind:'unavailable'};
   }else{
    // Render may return HTML (even HTTP 200) during a cold start.
    await r.body?.cancel().catch(()=>{});
   }
  }catch{/* Timeout/network/invalid JSON: retry only the safe GET. */}
  finally{clearTimeout(timer);signal.removeEventListener('abort',cancel)}
  if(signal.aborted)return {kind:'cancelled'};
  const remaining=deadline-now();
  if(remaining<=0||attempt===11)break;
  await wait(Math.min(remaining,[2000,3000,5000,8000][Math.min(attempt,3)]),signal);
 }
 return {kind:signal.aborted?'cancelled':'unavailable'};
}
