import test from 'node:test';
import assert from 'node:assert/strict';
import {emptyReportFilters,matchesReport,reportScore,reportSkillFit,postingStamp,reportOrder,queryTerms,canStartTracking,verificationLabel,countReportFilters} from '../src/discovery-filters.ts';
const today='2026-12-09',match=(row,filters,view='matches')=>matchesReport(row,view,{...emptyReportFilters,...filters},today);
test('date presets include today and exclude the next day, invalid dates and cutoff',()=>{
 assert.equal(match({posted_date:today},{postedDays:1}),true);
 assert.equal(match({posted_date:'2026-12-03'},{postedDays:7}),true);
 for(const date of ['2026-12-02','2026-12-10','2026-02-30','','0000-01-01','12/09/2026'])assert.equal(match({posted_date:date},{postedDays:7}),false,date);
 assert.equal(match({posted_date:''},{}),true);
 assert.equal(postingStamp('2024-02-29')!==null,true);
});
test('rank score and actual resume fit never substitute for each other',()=>{
 const row={match_score:'95',skill_match_pct:'60',resume_skill_match_pct:'70'};
 assert.equal(match(row,{minScore:80}),true);
 assert.equal(match(row,{minScore:80},'saved'),false);
 assert.equal(reportSkillFit(row),70);
 assert.equal(reportSkillFit({skill_match_pct:'60'}),60);
 assert.equal(reportScore({match_score:'0'},'matches'),0);
 for(const value of ['',undefined,'NaN','101','-1'])assert.equal(match({match_score:value},{minScore:80}),false);
 assert.equal(match({match_score:'100'},{minScore:80},'saved'),false);
});
test('active and sponsorship filters use explicit independent evidence',()=>{
 assert.equal(match({tracking_status:'Active',sponsorship:'Available (stated)'},{activeOnly:true}),false);
 const row={tracking_status:'Interested',status:'Active',sponsorship:'Available (stated)'};
 assert.equal(match(row,{activeOnly:true,sponsorshipOnly:true}),true);
 assert.equal(match({...row,verification_status:'Closed'},{activeOnly:true}),false);
 assert.equal(match({...row,sponsorship:'Not specified'},{sponsorshipOnly:true}),false);
 assert.equal(verificationLabel(row),'Active');
 assert.equal(countReportFilters({postedDays:7,minScore:80,activeOnly:false,sponsorshipOnly:true}),3);
});
test('multiword terms are case-insensitive, unique and independent of order',()=>{
 assert.deepEqual(queryTerms('  Python senior PYTHON  '),['python','senior']);
 assert.ok(queryTerms('python senior').every(term=>'senior software engineer python'.includes(term)));
});
test('date and score sorting place unknowns last without inventing scores',()=>{
 const rows=[{posted_date:'2026-12-10',match_score:''},{posted_date:'2026-12-08',match_score:'0'},{posted_date:'2026-12-09',match_score:'95'},{posted_date:'bad',match_score:'80'}];
 assert.deepEqual([...rows].sort((a,b)=>reportOrder(a,b,'recent','matches',today)).slice(0,2),[rows[2],rows[1]]);
 assert.deepEqual([...rows].sort((a,b)=>reportOrder(a,b,'score','matches',today)),[rows[2],rows[3],rows[1],rows[0]]);
});
test('save/apply actions cannot reset a tracked application or target a missing key',()=>{
 const row={job_key:'1',company:'Example'};
 for(const status of ['', 'New','Interested'])assert.equal(canStartTracking({...row,tracking_status:status}),true);
 for(const status of ['Applied','Interview','Offer','Accepted','Rejected','Withdrawn','unknown'])assert.equal(canStartTracking({...row,tracking_status:status}),false);
 assert.equal(canStartTracking({company:'Example',tracking_status:'New'}),false);
});
