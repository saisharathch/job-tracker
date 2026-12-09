import test from 'node:test';
import assert from 'node:assert/strict';
import {comparisonId,compareToggle,comparisonValue,comparisonLink} from '../src/job-comparison.ts';
const row=(n,company='Example')=>({job_key:String(n),company,title:'Engineer '+n,match_score:'90',resume_skill_match_pct:'75',application_notes:'private',job_url:'https://example.com/jobs/'+n});
test('limit, toggle, exact company/key identity, no private notes in snapshots',()=>{
 let items=[];for(let n=1;n<=4;n++)items=compareToggle(items,row(n),'jobs');
 assert.equal(items.length,3);assert.equal(items[0].row.application_notes,undefined);
 const remaining=compareToggle(items,row(1),'matches');assert.equal(remaining.length,2);
 assert.equal(compareToggle(remaining,row(2,'Another'),'jobs').length,3);
 assert.equal(comparisonId({company:'A'}),'');
 assert.equal(compareToggle(items,{company:'A'},'jobs'),items);
});
test('comparison never confuses keyword score, ranking or skill fit',()=>{
 const [browse]=compareToggle([],row(1),'jobs');
 const [report]=compareToggle([],{...row(2),resume_skill_match_pct:'',skill_match_pct:'60'},'matches');
 assert.equal(comparisonValue(browse,'Keyword score'),'90');assert.equal(comparisonValue(browse,'Rank score'),'Not provided');
 assert.equal(comparisonValue(report,'Rank score'),'90');assert.equal(comparisonValue(report,'Keyword score'),'Not provided');
 assert.equal(comparisonValue(report,'Resume skill fit'),'60%');
 assert.equal(comparisonValue(browse,'Compensation'),'Not provided');
});
test('remote and sponsorship preserve explicit evidence, missing values remain unknown',()=>{
 const [job]=compareToggle([],{...row(1),remote:'No',sponsorship:'Not specified',salary:'$100k–$130k'},'saved');
 assert.equal(comparisonValue(job,'Work arrangement'),'Not marked remote');
 assert.equal(comparisonValue(job,'Sponsorship'),'Not specified');
 assert.equal(comparisonValue(job,'Compensation'),'$100k–$130k');
 assert.equal(comparisonValue(job,'Employment type'),'Not provided');
});
test('only HTTP(S) listing links without embedded credentials accepted',()=>{
 assert.equal(comparisonLink('javascript:alert(1)'),'');assert.equal(comparisonLink('https://user:pass@example.com'),'');
 assert.equal(comparisonLink('https://example.com/job'),'https://example.com/job');
});
