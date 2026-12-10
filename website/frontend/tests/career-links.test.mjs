import test from 'node:test';
import assert from 'node:assert/strict';
import {companyCareerUrl,safeCareerUrl,careerPages,jobListingUrl} from '../src/career-links.ts';

test('known employer names navigate to employer career pages, not individual jobs',()=>{
 assert.equal(companyCareerUrl('Smartsheet'),'https://www.smartsheet.com/careers-list');
 assert.equal(companyCareerUrl('MongoDB, Inc.'),'https://www.mongodb.com/company/careers/see-jobs');
 assert.equal(companyCareerUrl('Elastic'),'https://jobs.elastic.co/');
 assert.equal(companyCareerUrl('Walmart Global Tech'),companyCareerUrl('Walmart'));
 assert.equal(companyCareerUrl('CVS Health'),'https://cvshealth.wd1.myworkdayjobs.com/en-US/CVS_Health_Careers');
 assert.equal(companyCareerUrl('Braze'),'https://job-boards.greenhouse.io/braze');
 assert.equal(companyCareerUrl('Hims & Hers'),companyCareerUrl('Hims and Hers'));
});
test('catalog links are HTTPS, never guessed from arbitrary company names',()=>{
 for(const url of Object.values(careerPages))assert.ok(safeCareerUrl(url),url);
 for(const company of ['unknown employer','constructor','__proto__'])assert.equal(companyCareerUrl(company),undefined);
 for(const url of ['javascript:alert(1)','data:text/html,hi','http://site.test','https://name:pass@site.test','//site.test','not-a-url'])assert.equal(companyCareerUrl('Unknown',url),undefined);
 assert.equal(companyCareerUrl('Custom Employer','https://employer.example/jobs'),'https://employer.example/jobs');
});

test('Walmart company links lead to the main careers homepage',()=>{
 for(const company of ['Walmart','Walmart Inc.','Walmart Global Tech','Walmart Labs']){
  assert.equal(companyCareerUrl(company,'https://walmart.wd504.myworkdayjobs.com/WalmartExternal'),'https://careers.walmart.com/us/en/home');
 }
});
test('Walmart listing links preserve the exact requisition on the employer website',()=>{
 const workday='https://walmart.wd504.myworkdayjobs.com/WalmartExternal/job/Bellevue-WA/Software-Engineer-III_R-2709824';
 const official='https://careers.walmart.com/us/en/jobs/R-2709824';
 assert.equal(jobListingUrl('Walmart',workday),official);
 assert.equal(jobListingUrl('Walmart Global Tech',workday.replace('/WalmartExternal','/en-US/WalmartExternal')),official);
 assert.equal(jobListingUrl('Walmart',official),official);
 assert.equal(jobListingUrl('Other employer',workday),workday);
 const lookalike=workday.replace('myworkdayjobs.com','myworkdayjobs.com.example');
 assert.equal(jobListingUrl('Walmart',lookalike),lookalike);
 const board='https://walmart.wd504.myworkdayjobs.com/WalmartExternal';
 assert.equal(jobListingUrl('Walmart',board),board);
 for(const invalid of ['javascript:alert(1)','https://user:pass@walmart.wd504.myworkdayjobs.com/WalmartExternal/job/Bellevue-WA/Software-Engineer-III_R-2709824'])assert.equal(jobListingUrl('Walmart',invalid),'');
});
