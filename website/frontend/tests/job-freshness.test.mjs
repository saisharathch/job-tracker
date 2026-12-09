import test from 'node:test';
import assert from 'node:assert/strict';
import {discoveryEligible,freshness} from '../src/job-freshness.ts';
test('recent discovery excludes expired age, invalid dates and explicit closure, not saved records',()=>{
 const today='2026-12-09';
 for(const view of ['matches','digest','insights']){
  assert.equal(discoveryEligible({posted_date:'2026-11-10'},view,today),true);
  for(const posted_date of ['2026-11-09','2026-12-10','2026-02-30',''])assert.equal(discoveryEligible({posted_date},view,today),false);
  assert.equal(discoveryEligible({posted_date:today,status:'Closed'},view,today),false);
 }
 assert.equal(discoveryEligible({posted_date:'2020-01-01',status:'Closed'},'saved',today),true);
});
test('observation is not closure or a new posting',()=>{
 const now=new Date('2026-12-09T12:00:00Z');
 assert.equal(freshness({last_seen:'2026-12-07 12:00'},now).label,'Last seen 2+ days ago');
 assert.equal(freshness({last_seen:'2026-12-09 11:00'},now).label,'Recently observed');
 assert.equal(freshness({last_seen:'2026-12-09 13:00'},now).label,'Posting date unknown');
 assert.equal(freshness({status:'Closed'},now).tone,'negative');
});
