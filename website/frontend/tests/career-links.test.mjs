import test from 'node:test';
import assert from 'node:assert/strict';
import {companyCareerUrl,safeCareerUrl,careerPages} from '../src/career-links.ts';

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
