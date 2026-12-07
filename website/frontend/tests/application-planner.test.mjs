import test from 'node:test';
import assert from 'node:assert/strict';
import {dateValue,addDays,utcToday,applicationPlan,filterActions} from '../src/application-planner.ts';
const today='2026-12-07';
const row=(job_key,fields={})=>({job_key,tracking_status:'Applied',application_date:'2026-12-01',...fields});
test('strict UTC dates and calendar rollover',()=>{
 assert.equal(dateValue('2026-02-30'),null);
 assert.equal(dateValue('2026-2-01'),null);
 assert.equal(dateValue('0000-01-01'),null);
 assert.equal(dateValue('2024-02-29'),Date.UTC(2024,1,29));
 assert.equal(addDays('2026-12-28',7),'2027-01-04');
 assert.equal(utcToday(new Date('2026-12-06T20:00:00-06:00')),today);
});
test('due, scheduled and suggested follow-ups are distinct with terminal states excluded',()=>{
 const plan=applicationPlan([
  row('overdue',{follow_up_date:'2026-12-06'}),
  row('due',{follow_up_date:today}),
  row('soon',{follow_up_date:'2026-12-08'}),
  row('suggested',{application_date:'2026-11-30'}),
  row('invalid',{follow_up_date:'bad',application_date:'2026-11-01'}),
  ...['Rejected','Accepted','Withdrawn','New',''].map((s,i)=>row('closed'+i,{tracking_status:s,follow_up_date:today,next_interview_date:today})),
 ],today);
 assert.deepEqual(plan.actions.map(a=>a.kind),['overdue','due','suggested','scheduled']);
 assert.equal(plan.due,2);assert.equal(plan.suggested,1);
 assert.equal(plan.activeCount,5);
 assert.deepEqual(filterActions(plan.actions,'attention',today).map(a=>a.kind),['overdue','due','suggested']);
});
test('interview boundary, past review, completed stages, and dual reminders',()=>{
 const plan=applicationPlan([
  row('dual',{tracking_status:'Interview',follow_up_date:today,next_interview_date:today}),
  row('seven',{next_interview_date:'2026-12-14'}),
  row('eight',{next_interview_date:'2026-12-15'}),
  row('past',{next_interview_date:'2026-12-06'}),
  row('completed',{next_interview_date:today,interview_stage:'Completed'}),
 ],today);
 assert.equal(plan.interviews7,2);
 assert.equal(plan.actions.filter(a=>a.row.job_key==='dual').length,2);
 assert.equal(filterActions(plan.actions,'interviews',today).length,4);
 assert.equal(filterActions(plan.actions,'attention',today).length,4);
 assert.equal(filterActions(plan.actions,'followups',today).length,1);
 assert.equal(plan.actions.some(a=>a.row.job_key==='completed'),false);
});
test('activity windows include today, not future, invalid or missing dates',()=>{
 const plan=applicationPlan([
 row('now',{application_date:today}),row('six',{application_date:'2026-12-01'}),
 row('seven',{application_date:'2026-11-30'}),row('29',{application_date:'2026-11-08',tracking_status:'Rejected'}),
 row('30',{application_date:'2026-11-07',tracking_status:'Accepted'}),
 row('future',{application_date:'2026-12-08'}),row('missing',{application_date:''}),
 row('invalid',{application_date:'2026-11-31'}),row('',{application_date:today})],today);
 assert.equal(plan.applied7,2);assert.equal(plan.applied30,4);assert.equal(plan.missing,2);
 assert.equal(plan.counts.Rejected,1);assert.equal(plan.counts.Accepted,1);assert.equal(plan.counts.Applied,6);
});
