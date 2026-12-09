import test from 'node:test';
import assert from 'node:assert/strict';
import {onRequest} from '../functions/api/[[path]].js';
const base='https://job-tracker-ekl.pages.dev';
const req=(path,init)=>new Request(base+path,init);
test('edge is opt-in and only supported GET requests are routed',async t=>{
 let edge=0,render=0;
 const env={EDGE_READS_ENABLED:'true',EDGE_READS:{fetch:async()=>{edge++;return Response.json({email:'owner@example.com'})}}};
 t.mock.method(globalThis,'fetch',async()=>{render++;return Response.json({ok:true})});
 assert.equal((await onRequest({request:req('/api/session'),env})).headers.get('x-tracker-backend'),'edge');
 await onRequest({request:req('/api/session'),env:{...env,EDGE_READS_ENABLED:'false'}});
 await onRequest({request:req('/api/session',{method:'POST',body:'{}'}),env});
 await onRequest({request:req('/api/jobs'),env});
 await onRequest({request:req('/api/session',{headers:{Authorization:'Bearer test'}}),env});
 assert.equal(edge,1);assert.equal(render,4);
});
test('unavailable or non-JSON edge falls back once; deny does not fall back',async t=>{
 let render=0;
 t.mock.method(globalThis,'fetch',async()=>{render++;return Response.json({ok:true})});
 for(const response of [Response.json({}, {status:503}), new Response('<html>error</html>')]){
  const env={EDGE_READS_ENABLED:'true',EDGE_READS:{fetch:async()=>response}};
  assert.equal((await onRequest({request:req('/api/views/matches'),env})).headers.get('x-tracker-backend'),'render');
 }
 for(const status of [401,403]){
  const env={EDGE_READS_ENABLED:'true',EDGE_READS:{fetch:async()=>Response.json({detail:'denied'},{status})}};
  const r=await onRequest({request:req('/api/session'),env});
  assert.equal(r.status,status);assert.equal(r.headers.get('cache-control'),'private, no-store');
 }
 assert.equal(render,2);
});

test('new report paths use edge but an old Worker safely falls back',async t=>{
 let render=0;
 t.mock.method(globalThis,'fetch',async()=>{render++;return Response.json({columns:[],rows:[]})});
 for(const route of ['insights','analytics','audit','unknown']){
  const good={EDGE_READS_ENABLED:'true',EDGE_READS:{fetch:async()=>Response.json({columns:[],rows:[]})}};
  const old={EDGE_READS_ENABLED:'true',EDGE_READS:{fetch:async()=>Response.json({detail:'unsupported'},{status:503})}};
  assert.equal((await onRequest({request:req('/api/views/'+route),env:good})).headers.get('x-tracker-backend'),'edge');
  assert.equal((await onRequest({request:req('/api/views/'+route),env:old})).headers.get('x-tracker-backend'),'render');
 }
 assert.equal(render,4);
});

test('explicit reload bypasses even an available edge Worker',async t=>{
 let edge=0,render=0;
 const env={EDGE_READS_ENABLED:'true',EDGE_READS:{fetch:async()=>{edge++;return Response.json({rows:[]})}}};
 t.mock.method(globalThis,'fetch',async url=>{render++;assert.equal(new URL(url).search,'?refresh=true');return Response.json({rows:[{title:'Latest'}]})});
 for(const route of ['matches','insights','analytics','audit','unknown']){
  const r=await onRequest({request:req('/api/views/'+route+'?refresh=true'),env});
  assert.equal(r.headers.get('x-tracker-backend'),'render');
  assert.equal((await r.json()).rows[0].title,'Latest');
 }
 assert.equal(edge,0);assert.equal(render,5);
});
