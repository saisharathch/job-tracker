import test from 'node:test';
import assert from 'node:assert/strict';
import {onRequest} from '../functions/api/[[path]].js';
const url='https://job-tracker-ekl.pages.dev/api/session';
test('proxy never exposes Render HTML or redirects, including HTTP 200 cold starts',async t=>{
 for(const upstream of [new Response('<html>Render</html>',{headers:{'Content-Type':'text/html'}}),new Response('<html>Render</html>',{status:503,headers:{'Content-Type':'text/html'}}),new Response('{"redirect":true}',{status:302,headers:{'Content-Type':'application/json','Location':'https://private-job-tracker.onrender.com/'}})]){
  t.mock.method(globalThis,'fetch',async()=>upstream);
  const r=await onRequest({request:new Request(url)});
  assert.equal(r.status,503);assert.equal(r.headers.get('location'),null);assert.equal(r.headers.get('cache-control'),'private, no-store');assert.equal(r.headers.get('retry-after'),'5');assert.ok((await r.json()).detail);
  t.mock.restoreAll();
 }
});
test('proxy passes genuine JSON authentication responses and preserves origin/cookies',async t=>{
 t.mock.method(globalThis,'fetch',async(target,opts)=>{
  assert.equal(target.origin,'https://private-job-tracker.onrender.com');assert.equal(target.pathname,'/api/session');assert.equal(opts.redirect,'manual');assert.equal(opts.headers.get('accept'),'application/json');assert.equal(opts.headers.get('origin'),'https://job-tracker-ekl.pages.dev');assert.equal(opts.headers.get('cookie'),'example=private');
  return Response.json({detail:'Sign in'},{status:401});
 });
 const r=await onRequest({request:new Request(url,{headers:{Origin:'https://job-tracker-ekl.pages.dev',Cookie:'example=private'}})});
 assert.equal(r.status,401);assert.equal(r.headers.get('cache-control'),'private, no-store');assert.equal((await r.json()).detail,'Sign in');
});
test('proxy calls upstream once for a failed mutation',async t=>{
 let calls=0;t.mock.method(globalThis,'fetch',async()=>{calls++;throw Error('offline')});
 const r=await onRequest({request:new Request(url,{method:'POST',body:'{}'})});
 assert.equal(calls,1);assert.equal(r.status,503);
});
