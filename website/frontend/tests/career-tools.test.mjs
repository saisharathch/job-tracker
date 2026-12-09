import test from 'node:test';
import assert from 'node:assert/strict';
import {importLeads,normalizeContact,skillEvidence,interviewCalendar,newMatchRows,outreachDraft,localKey} from '../src/career-tools.ts';
test('external leads validate URLs, deduplicate, and refuse credentials',()=>{
 const l={title:'Engineer',url:'https://example.com/job',company:'Example'};
 assert.deepEqual(importLeads(JSON.stringify([l,l]),[]),[l]);
 for(const url of ['javascript:alert(1)','https://user:pass@example.com','file:///etc/passwd'])assert.throws(()=>importLeads(JSON.stringify([{...l,url}]),[]),/Invalid/);
 assert.throws(()=>importLeads('{}',[]),/100 leads/);
 assert.equal(normalizeContact({name:'X',company:'Y',link:'javascript:alert(1)'}),null);
 assert.notEqual(localKey('a@example.com','leads'),localKey('b@example.com','leads'));
});
test('skill evidence distinguishes unknown from zero and deduplicates',()=>{
 assert.deepEqual(skillEvidence({resume_skill_match_pct:'0',missing_resume_skills:'SQL, SQL; Java'}),{fit:0,matched:[],gaps:['SQL','Java']});
 assert.equal(skillEvidence({}).fit,undefined);
});
test('alerts require actual valid date and match score',()=>{
 const rows=[{posted_date:'2026-12-08',match_score:'90'},{posted_date:'2026-12-08',match_score:'90',status:'Closed'},{posted_date:'2026-12-10',match_score:'99'},{posted_date:'2026-12-08',match_score:''}];
 assert.deepEqual(newMatchRows(rows,'2026-12-08','2026-12-09',80),[rows[0]]);
});
test('calendar exports only recorded dates and escapes injected newlines',()=>{
 const r={job_key:'a',tracking_status:'Interview',title:'Test, role\nBEGIN:VEVENT',company:'X',next_interview_date:'2026-12-10',follow_up_date:'2026-12-11'};
 const text=interviewCalendar([r],'2026-12-09',new Date('2026-12-09T00:00:00Z'));
 assert.equal(text.match(/BEGIN:VEVENT\r\n/g).length,2);
 assert.match(text,/DTSTART;VALUE=DATE:20261210/);assert.match(text,/DTEND;VALUE=DATE:20261211/);
 assert.match(text,/Test\\, role\\nBEGIN:VEVENT/);
 assert.ok(!text.includes('ATTENDEE'));
 assert.match(outreachDraft({name:'Jane Doe',company:'X',link:''},'Engineer','intro'),/Hi Jane/);
});
