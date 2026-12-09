import test from 'node:test';
import assert from 'node:assert/strict';
import {groupDetails,locationPreview} from '../src/job-detail.ts';
test('detail sections preserve populated fields and avoid duplicated header facts',()=>{
 const row={title:'Engineer',company:'Smartsheet',job_url:'https://example.com/job',careers_url:'https://example.com/jobs',rank:'9',posted_date:'2026-12-01',location:'Remote',tech_stack:'Python',score_basis:'recency',application_notes:'Email recruiter',new_field:'preserve',empty:''};
 const groups=groupDetails(row,['rank','posted_date']);
 assert.deepEqual(groups.map(x=>x.title),['Job overview','Match details','Application','Additional details']);
 assert.deepEqual(groups.flatMap(x=>x.fields.map(f=>f.key)),['location','score_basis','tech_stack','application_notes','new_field']);
 assert.equal(groups[3].fields[0].value,'preserve');
});
test('multi-location preview preserves full location text for the expandable details',()=>{
 assert.deepEqual(locationPreview('Remote, USA'),{text:'Remote, USA',remaining:0});
 assert.deepEqual(locationPreview('Texas; Alabama; California; Washington'),{text:'Texas; Alabama',remaining:2});
 assert.deepEqual(locationPreview('Texas; Alabama'),{text:'Texas; Alabama',remaining:0});
});

test('skill fit and job description evidence appear in their own sections',()=>{
 const groups=groupDetails({skill_match_pct:'80',match_score:'90',qualifications:'Python required',evidence_quality:'ATS description',skills_to_review:'SQL'});
 assert.deepEqual(groups.map(g=>g.title),['Match details','Job requirements and evidence']);
 assert.deepEqual(groups[0].fields.map(f=>f.key),['match_score','skill_match_pct','skills_to_review']);
});
