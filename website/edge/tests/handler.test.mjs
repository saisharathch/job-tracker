import test from 'node:test';
import assert from 'node:assert/strict';
import {handle} from '../handler.mjs';
const env={GOOGLE_CLIENT_ID:'client',ALLOWED_EMAILS:' Owner@EXAMPLE.com '};
const token='a'.repeat(43);
const url='https://job-tracker-ekl.pages.dev';
const req=(path,headers={Cookie:'__Host-jt_session='+token})=>new Request(url+path,{headers});
test('public config and unsigned session never call SQL',async()=>{
 let called=0;const read=()=>{called++};
 assert.deepEqual(await (await handle(req('/api/config',{}),env,read)).json(),{google_client_id:'client'});
 assert.equal((await handle(req('/api/session',{}),env,read)).status,401);
 assert.equal((await handle(req('/api/session',{Cookie:'__Host-jt_session='+token+'; __Host-jt_session='+token}),env,read)).status,401);
 assert.equal(called,0);
});
test('valid cookie is hashed; authorized session no-store',async()=>{
 const r=await handle(req('/api/session'),env,async(hash,route,allowed)=>{
  assert.match(hash,/^[a-f0-9]{64}$/);assert.notEqual(hash,token);
  assert.equal(route,'session');assert.deepEqual(allowed,['owner@example.com']);
  return {status:200,data:{email:'owner@example.com'}};
 });
 assert.equal(r.status,200);assert.equal(r.headers.get('cache-control'),'private, no-store');
 assert.deepEqual(await r.json(),{email:'owner@example.com'});
});
test('denied, expired, stale, unconfigured and database failures',async()=>{
 for(const status of [401,403,503]){
  assert.equal((await handle(req('/api/views/matches'),env,async()=>({status}))).status,status);
 }
 assert.equal((await handle(req('/api/session'),{},async()=>{throw Error('must not call')})).status,503);
 const error=await handle(req('/api/session'),env,async()=>{throw Error('private password')});
 assert.equal(error.status,503);assert.doesNotMatch(await error.text(),/password/);
});
test('only exact read routes and query shapes are supported',async()=>{
 const read=async()=>{throw Error('must not call')};
 for(const path of ['/api/jobs','/api/views/applications','/api/views/matches?unexpected=true','/api/session?foo=1']){
  assert.equal((await handle(req(path),env,read)).status,503);
 }
 assert.equal((await handle(new Request(url+'/api/session',{method:'POST'}),env,read)).status,503);
 assert.equal((await handle(req('/api/session',{Authorization:'Bearer token'}),env,read)).status,503);
 let calls=0;
 const r=await handle(req('/api/views/matches?refresh=true'),env,async()=>{calls++;return {status:200,data:{columns:['title'],rows:[]}}});
 assert.equal(r.status,503);
 assert.equal(calls,0);
});

test('Phase 20 reports use explicit route and preserve auth denials; old DB errors fallback',async()=>{
 for(const route of ['insights','analytics','audit','unknown']){
  const response=await handle(req('/api/views/'+route),env,async(hash,actual)=>{
   assert.equal(actual,route);return {status:200,data:{columns:['name'],rows:[]}};
  });
  assert.equal(response.status,200);
  assert.equal((await handle(req('/api/views/'+route),env,async()=>({status:403}))).status,403);
  assert.equal((await handle(req('/api/views/'+route),env,async()=>{throw Error('missing function')})).status,503);
 }
});
