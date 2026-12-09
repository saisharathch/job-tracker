import test from 'node:test';
import assert from 'node:assert/strict';
import {RefreshState,newerSnapshot,AUTO_REFRESH_MS,LAST_RESULTS_MS} from '../src/refresh-state.ts';

test('timer, focus and visibility triggers share a one-minute attempt cooldown, even after failure',()=>{
 let now=0;const state=new RefreshState(()=>now);
 assert.equal(state.due('account','jobs'),true);
 state.attempt('account','jobs');
 assert.equal(state.due('account','jobs'),false);
 now=AUTO_REFRESH_MS-1;assert.equal(state.due('account','jobs'),false);
 assert.equal(state.due('account','other'),true);
 assert.equal(state.due('different','jobs'),true);
 now++;assert.equal(state.due('account','jobs'),true);
});
test('last successful page is isolated by account and full request key, and not overwritten by a failed attempt',()=>{
 let now=0;const state=new RefreshState(()=>now);
 state.remember('a','jobs?offset=20',{rows:[1]});
 now=60_000;state.attempt('a','jobs?offset=20');
 assert.deepEqual(state.previous('a','jobs?offset=20'),{rows:[1]});
 assert.equal(state.previous('a','jobs?offset=0'),undefined);
 assert.equal(state.previous('b','jobs?offset=20'),undefined);
 now=LAST_RESULTS_MS;assert.equal(state.previous('a','jobs?offset=20'),undefined);
 state.remember('a','jobs?offset=20',{rows:[2]});state.clear();
 assert.equal(state.previous('a','jobs?offset=20'),undefined);
 assert.equal(state.due('a','jobs?offset=20'),true);
});
test('last results do not cross the UTC posting-day boundary',()=>{
 let now=Date.parse('2026-12-09T23:59:59Z');const state=new RefreshState(()=>now);
 state.remember('a','jobs',[1]);now+=2000;
 assert.equal(state.previous('a','jobs'),undefined);
});
test('only strictly newer valid snapshot timestamps invalidate caches',()=>{
 const a='2026-12-09T12:00:00Z',b='2026-12-09T15:00:00Z';
 assert.equal(newerSnapshot(a,b),true);
 assert.equal(newerSnapshot(b,a),false);
 assert.equal(newerSnapshot(a,'2026-12-09T06:00:00-06:00'),false);
 assert.equal(newerSnapshot(a,'unknown'),false);
});
