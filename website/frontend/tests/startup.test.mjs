import test from 'node:test';
import assert from 'node:assert/strict';
import {restoreSession,isJson} from '../src/startup.ts';
const json=(body,status=200)=>Response.json(body,{status});
const html=(status=200)=>new Response('<html>Render waking</html>',{status,headers:{'content-type':'text/html'}});
const run=async responses=>{
 let calls=0;const attempts=[],waits=[];
 const result=await restoreSession({signal:new AbortController().signal,fetcher:async(url,opts)=>{
  assert.equal(url,'/api/session');assert.equal(opts.method,undefined);assert.equal(opts.headers.Accept,'application/json');assert.equal(opts.redirect,'error');
  const value=responses[calls++];
  if(value instanceof Error)throw value;
  return value;
 },onAttempt:n=>attempts.push(n),wait:async ms=>{waits.push(ms)}});
 return {result,calls,attempts,waits};
};
test('cold-start HTML, proxy 503 and malformed JSON retry until authenticated',async()=>{
 const x=await run([html(),json({detail:'Starting'},503),json({}),json({email:'example@example.com'})]);
 assert.deepEqual(x.result,{kind:'ready',email:'example@example.com'});assert.equal(x.calls,4);assert.deepEqual(x.waits,[2000,3000,5000]);
});
test('only JSON auth failures stop startup and allow sign-in',async()=>{
 const x=await run([html(403),json({detail:'Sign in'},401)]);
 assert.deepEqual(x.result,{kind:'sign-in'});assert.equal(x.calls,2);
 assert.deepEqual((await run([json({detail:'Denied'},403)])).result,{kind:'forbidden'});
});
test('network errors are bounded; no automatic sign-in when backend unavailable',async()=>{
 const x=await run(Array.from({length:12},()=>new Error('offline')));
 assert.deepEqual(x.result,{kind:'unavailable'});assert.equal(x.calls,12);assert.equal(x.waits.length,11);
});
test('time budget stops retries and request abort is forwarded',async()=>{
 let clock=0,calls=0;
 const result=await restoreSession({signal:new AbortController().signal,budgetMs:3100,now:()=>clock,fetcher:async()=>{calls++;return html()},wait:async ms=>{clock+=ms}});
 assert.deepEqual(result,{kind:'unavailable'});assert.equal(calls,2);
 const controller=new AbortController();
 const aborted=await restoreSession({signal:controller.signal,fetcher:async(_url,opts)=>{controller.abort();assert.equal(opts.signal.aborted,true);throw new Error('cancelled')}});
 assert.deepEqual(aborted,{kind:'cancelled'});
});
test('per-attempt timeout aborts a pending GET',async()=>{
 let calls=0;
 const result=await restoreSession({signal:new AbortController().signal,timeoutMs:5,fetcher:async(_url,opts)=>{
  if(++calls===2)return json({detail:'Sign in'},401);
  return new Promise((_,reject)=>opts.signal.addEventListener('abort',()=>reject(Error('timed out')),{once:true}));
 },wait:async()=>{}});
 assert.deepEqual(result,{kind:'sign-in'});assert.equal(calls,2);
});
test('JSON type detection distinguishes HTML and accepts problem JSON',()=>{
 assert.equal(isJson('application/json; charset=utf-8'),true);assert.equal(isJson('application/problem+json'),true);assert.equal(isJson('text/html'),false);assert.equal(isJson('application/jsonp'),false);
});
