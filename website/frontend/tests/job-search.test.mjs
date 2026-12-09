import test from 'node:test';
import assert from 'node:assert/strict';
import {browseJobsPath,defaultAdvancedFilters,activeAdvancedCount,validResumeMatch,normalizeSalaryRange} from '../src/job-search.ts';

test('canonical request keys reuse equivalent searches and include all filters',()=>{
  const options={...defaultAdvancedFilters,role:'Backend',skill:'C++',sponsorship:'Available (stated)',remoteOnly:true,maxAgeDays:7,minMatch:80};
  const path=browseJobsPath(2,'Engineer PYTHON','A&B','Austin, TX','New','recommended',options);
  assert.equal(path,browseJobsPath(2,'python   engineer engineer','A&B','Austin, TX','New','recommended',options));
  const p=new URL(path,'https://example.test').searchParams;
  assert.deepEqual(Object.fromEntries(p),{limit:'20',offset:'40',q:'engineer python',company:'A&B',location:'Austin, TX',status:'New',sort:'recommended',role:'Backend',skill:'C++',sponsorship:'Available (stated)',remote_only:'true',max_age_days:'7',min_match:'80'});
  for(const key of Object.keys(options))assert.notEqual(path,browseJobsPath(2,'Engineer PYTHON','A&B','Austin, TX','New','recommended',{...options,[key]:defaultAdvancedFilters[key]}));
  assert.equal(activeAdvancedCount(options),6);
  assert.equal(activeAdvancedCount(defaultAdvancedFilters),0);
});
test('zero is known resume fit but missing and invalid values are unscored',()=>{
  assert.equal(validResumeMatch('0'),0);
  assert.equal(validResumeMatch('90'),90);
  for(const v of ['',null,undefined,'NaN','Infinity','101','-1',' '])assert.equal(validResumeMatch(v),undefined);
});

test('salary range requests are validated and unique for each amount and pay period',()=>{
 const salaryRange={period:'annual',min:100000,max:180000};
 const options={...defaultAdvancedFilters,salaryRange};
 const path=browseJobsPath(0,'','','','','default',options);
 const p=new URL(path,'https://example.test').searchParams;
 assert.equal(p.get('salary_period'),'annual');assert.equal(p.get('salary_min'),'100000');assert.equal(p.get('salary_max'),'180000');
 assert.equal(activeAdvancedCount(options),1);
 assert.notEqual(path,browseJobsPath(0,'','','','','default',{...options,salaryRange:{...salaryRange,period:'unspecified'}}));
 assert.notEqual(path,browseJobsPath(0,'','','','','default',{...options,salaryRange:{...salaryRange,min:110000}}));
 assert.deepEqual(normalizeSalaryRange({period:'hourly',max:80}),{period:'hourly',max:80});
 for(const bad of [{period:'annual',min:0},{period:'annual',min:2,max:1},{period:'monthly',min:5},{period:'annual'},{period:'annual',min:'100'},{period:'hourly',min:1.5}]){
  assert.equal(normalizeSalaryRange(bad),undefined);
  assert.equal(new URL(browseJobsPath(0,'','','','','default',{...options,salaryRange:bad}),'https://example.test').searchParams.has('salary_min'),false);
 }
});
