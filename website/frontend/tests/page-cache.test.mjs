import test from 'node:test';
import assert from 'node:assert/strict';
import {PageRequests} from '../src/page-cache.ts';

test('same pending read shares a promise and fresh navigation uses memory',async()=>{
 let calls=0;
 const cache=new PageRequests(()=>0);
 const load=async()=>++calls;
 const a=cache.request('jobs',load,true),b=cache.request('jobs',load,true);
 assert.equal(a,b);assert.equal(await a,1);
 assert.equal(await cache.request('jobs',load,true),1);
 assert.equal(calls,1);
});
test('entries expire, explicit reload bypasses and LRU is bounded',async()=>{
 let now=0;let calls=0;
 const cache=new PageRequests(()=>now,30,2);
 const load=async()=>++calls;
 await cache.request('a',load,true);
 now=31;await cache.request('a',load,true);
 await cache.request('a',load,true,true);
 await cache.request('b',load,true);
 await cache.request('c',load,true);
 assert.equal(calls,5);assert.equal(cache.peek('a'),undefined);
 assert.ok(cache.peek('c'));
});
test('mutable reads deduplicate pending only and never cache',async()=>{
 let calls=0;const cache=new PageRequests(()=>0);
 const load=async()=>++calls;
 await Promise.all([cache.request('applications',load,false),cache.request('applications',load,false)]);
 assert.equal(calls,1);
 assert.equal(await cache.request('applications',load,false),2);
 assert.equal(cache.peek('applications'),undefined);
});
test('clear aborts pending work and ignores stale completion',async()=>{
 const cache=new PageRequests(()=>0);
 let resolve,signal;
 const pending=cache.request('jobs',s=>{signal=s;return new Promise(r=>{resolve=r})},true);
 await Promise.resolve();
 cache.clear();assert.equal(signal.aborted,true);
 await cache.request('jobs',async()=>2,true);
 resolve(1);await pending;
 assert.equal(cache.fresh('jobs').data,2);
});
test('UTC rollover invalidates even recently cached data',async()=>{
 let now=Date.parse('2026-12-06T23:59:59Z');const cache=new PageRequests(()=>now);
 await cache.request('jobs',async()=>1,true);
 now+=2000;assert.equal(cache.peek('jobs'),undefined);
});
test('failed requests can retry and pending cache is bounded',async()=>{
 const cache=new PageRequests(()=>0,30000,24,2);
 let firstSignal,complete;
 const a=cache.request('a',s=>{firstSignal=s;return new Promise(r=>{complete=r})},true);
 await Promise.resolve();
 const b=cache.request('b',async()=>2,true);
 const c=cache.request('c',async()=>3,true);
 assert.equal(firstSignal.aborted,true);
 complete(1);await Promise.all([a,b,c]);assert.equal(cache.peek('a'),undefined);
 await assert.rejects(cache.request('failure',async()=>{throw Error('network')},true));
 assert.equal(await cache.request('failure',async()=>4,true),4);
});
