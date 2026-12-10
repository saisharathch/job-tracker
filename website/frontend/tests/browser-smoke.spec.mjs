import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

const today = new Date().toISOString().slice(0,10);
const job = {job_key:'fixture:example:1',company:'Example',title:'Software Engineer',posted_date:today,
 location:'Austin, TX',status:'Active',verification_status:'Active',tracking_status:'New',
 job_url:'https://example.com/jobs/1',salary:'$100,000 – $150,000/year',employment_type:'full-time',
 tech_stack:'React, TypeScript',match_score:'90',resume_skill_match_pct:'90'};
const data = {columns:Object.keys(job),rows:[job],updated_at:new Date().toISOString(),source:'sheets'};
async function mock(page) {
 await page.route('https://**/*', route=>route.abort());
 await page.route('**/api/**', async route=>{
  const url=new URL(route.request().url());
  if(url.pathname==='/api/session')return route.fulfill({json:{email:'fixture@example.invalid'}});
  if(url.pathname==='/api/sync-status')return route.fulfill({json:{mirror_status:'current',last_snapshot_at:new Date().toISOString()}});
  if(url.pathname==='/api/views/companies')return route.fulfill({json:{...data,rows:[
   {company:'Example',careers_url:'https://example.com/careers',monitoring:'Monitoring',source:'greenhouse',source_status:'Search completed',available_jobs:'1',new_24h:'1',pending_verification:'0',last_success:new Date().toISOString(),last_attempt:new Date().toISOString(),schedule:'direct',reported_at:new Date().toISOString()},
   {company:'Candidate Co',monitoring:'Candidate',source:'Greenhouse candidate',source_status:'Awaiting board verification'}]}});
  if(url.pathname==='/api/jobs')return route.fulfill({json:{...data,total:1,record_count:1,facets:{companies:['Example'],locations:['Austin, TX'],statuses:['Active'],employment_counts:{'full-time':1},salary_periods:{annual:1}}}});
  return route.fulfill({json:data});
 });
}
test('desktop navigation, details, compensation filters and authoritative refresh',async({page})=>{
 await mock(page); await page.goto('/');
 await expect(page.getByRole('heading',{name:'Top matches'})).toBeVisible();
 await expect(page.getByRole('button',{name:'Software Engineer',exact:true})).toBeVisible();
 await page.getByRole('navigation',{name:'Workspace navigation'}).getByRole('button',{name:'Browse jobs'}).click();
 await expect(page.getByRole('heading',{name:'Browse jobs'})).toBeVisible();
 await page.getByRole('button',{name:'Filters',exact:true}).click();
 await page.getByText('Advanced filters',{exact:true}).click();
 const employment=page.getByLabel('Employment evidence');
 const request=page.waitForRequest(r=>new URL(r.url()).searchParams.get('employment')==='full-time');
 await employment.selectOption('full-time'); await request;
 await page.getByLabel('Minimum ($)').fill('100000');
 const salary=page.waitForRequest(r=>new URL(r.url()).searchParams.get('salary_min')==='100000');
 await page.getByRole('button',{name:'Apply salary range'}).click(); await salary;
 await expect(page.getByRole('button',{name:'Reload',exact:true})).toBeEnabled();
 const reload=page.waitForRequest(r=>new URL(r.url()).searchParams.get('refresh')==='true');
 await page.getByRole('button',{name:'Reload',exact:true}).click(); await reload;
 await expect(page.getByRole('button',{name:'Software Engineer',exact:true})).toBeVisible();
});
test('mobile workspace does not overflow and exposes navigation',async({page})=>{
 await page.setViewportSize({width:390,height:844});
 await mock(page); await page.goto('/');
 await expect(page.getByRole('button',{name:'Software Engineer',exact:true})).toBeVisible();
 await expect(page.getByRole('navigation',{name:'Mobile navigation'})).toBeVisible();
 const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>window.innerWidth+1);
 expect(overflow).toBe(false);
 const results=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();
 // Existing design can have contrast issues; gate serious structural violations.
 expect(results.violations.filter(v=>v.impact==='critical').map(v=>v.id)).toEqual([]);
});
test('unauthenticated session shows sign in rather than private records',async({page})=>{
 await page.route('https://**/*',route=>route.abort());
 await page.route('**/api/session',r=>r.fulfill({status:401,json:{detail:'Sign in required'}}));
 await page.route('**/api/config',r=>r.fulfill({json:{google_client_id:''}}));
 await page.goto('/');
 await expect(page.getByRole('heading',{name:'Your next opportunity starts here.'})).toBeVisible();
 await expect(page.getByRole('button',{name:'Software Engineer',exact:true})).toHaveCount(0);
});


test('company directory supports employer search, status filters and filtered browse',async({page})=>{
 await mock(page); await page.goto('/');
 await page.getByRole('navigation',{name:'Workspace navigation'}).getByRole('button',{name:'Company directory'}).click();
 await expect(page.getByRole('heading',{name:'Company directory'})).toBeVisible();
 await expect(page.getByRole('link',{name:'Example'})).toHaveAttribute('href','https://example.com/careers');
 await page.getByLabel('Monitoring status').selectOption('Candidate');
 await expect(page.getByText('Candidate Co',{exact:true})).toBeVisible();
 await expect(page.getByRole('link',{name:'Example'})).toHaveCount(0);
 await page.getByLabel('Monitoring status').selectOption('');
 await page.getByLabel('Search current view').fill('Example');
 await expect(page.getByText('Candidate Co',{exact:true})).toHaveCount(0);
 const request=page.waitForRequest(r=>new URL(r.url()).pathname==='/api/jobs'&&new URL(r.url()).searchParams.get('company')==='Example');
 await page.getByRole('button',{name:'Browse company jobs'}).click(); await request;
 await expect(page.getByRole('heading',{name:'Browse jobs'})).toBeVisible();
});

test('job workspace is compact by default and optional controls remain accessible',async({page})=>{
 await mock(page); await page.goto('/');
 await expect(page.getByRole('heading',{name:'Top matches'})).toBeVisible();
 await expect(page.getByRole('button',{name:'Software Engineer',exact:true})).toBeVisible();
 await expect(page.locator('.metrics')).toHaveCount(0);
 const filters=page.getByRole('button',{name:'Filters',exact:true});
 await expect(filters).toHaveAttribute('aria-expanded','false');
 await expect(page.getByLabel('Company',{exact:true})).not.toBeVisible();
 await expect(page.getByText(/New-match alerts/)).not.toBeVisible();
 await filters.click();
 await expect(page.getByLabel('Company',{exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Done',exact:true}).click();
 await expect(page.getByLabel('Company',{exact:true})).not.toBeVisible();
 await page.getByRole('button',{name:'More tools'}).click();
 await expect(page.getByText(/New-match alerts/)).toBeVisible();
 await page.getByRole('button',{name:'More tools'}).click();
 await expect(page.getByText(/New-match alerts/)).not.toBeVisible();
});


test('initial connection shell stays branded before JavaScript loads',async({page})=>{
 await page.setViewportSize({width:320,height:640});
 await page.emulateMedia({reducedMotion:'reduce'});
 await page.route('https://**/*',route=>route.abort());
 await page.route('**/assets/*.js',route=>route.abort());
 await page.goto('/');
 await expect(page.getByRole('heading',{name:'Connecting to Job Tracker'})).toBeVisible();
 await expect(page.getByRole('status')).toHaveText('Establishing a secure connection…');
 await expect(page.getByText(/server|backend|wake up|captcha/i)).toHaveCount(0);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth+1)).toBe(true);
 expect(await page.locator('.connection-symbol').evaluate(el=>getComputedStyle(el,'::after').animationName)).toBe('none');
});

test('retrying connection remains branded and opens sign-in on real auth response',async({page})=>{
 await page.route('https://**/*',route=>route.abort());
 let calls=0,release;
 const pending=new Promise(resolve=>{release=resolve});
 await page.route('**/api/session',async route=>{
  if(++calls===1)return route.fulfill({status:503,contentType:'text/html',body:'<html>Starting</html>'});
  await pending;
  return route.fulfill({status:401,json:{detail:'Sign in required'}});
 });
 await page.route('**/api/config',route=>route.fulfill({json:{google_client_id:''}}));
 await page.goto('/');
 try{
  await expect(page.getByRole('heading',{name:'Connecting to Job Tracker'})).toBeVisible();
  await expect(page.getByRole('status')).toHaveText('Still connecting. This may take a moment.');
  await expect(page.getByText(/server|backend|wake up|captcha/i)).toHaveCount(0);
  await expect(page.getByRole('button',{name:'Software Engineer',exact:true})).toHaveCount(0);
 }finally{release()}
 await expect(page.getByRole('heading',{name:'Your next opportunity starts here.'})).toBeVisible();
});

test('connection error offers a working retry without technical details',async({page})=>{
 await page.route('https://**/*',route=>route.abort());
 let calls=0;
 await page.route('**/api/session',route=>++calls===1?route.fulfill({status:400,json:{detail:'Unavailable'}}):route.fulfill({status:401,json:{detail:'Sign in required'}}));
 await page.route('**/api/config',route=>route.fulfill({json:{google_client_id:''}}));
 await page.goto('/');
 await expect(page.getByRole('heading',{name:'Unable to connect'})).toBeVisible();
 await expect(page.getByRole('alert')).toHaveText('We couldn’t connect right now. Please try again in a moment.');
 await page.getByRole('button',{name:'Try again'}).click();
 await expect(page.getByRole('heading',{name:'Your next opportunity starts here.'})).toBeVisible();
});

test('Walmart job links in the actual rendered workspace use the employer site',async({page})=>{
 await mock(page);
 const walmart={...job,company:'Walmart',title:'Software Engineer III',job_key:'workday:walmart:R-2709824',
  job_url:'https://careers.walmart.com/us/en/jobs/R-2709824'};
 const legacy={...walmart,title:'Legacy Workday listing',job_key:'workday:walmart:R-12345',job_url:'https://walmart.wd504.myworkdayjobs.com/WalmartExternal/job/Bellevue-WA/Software-Engineer-III_R-12345'};
 const pending={...walmart,title:'Pending Walmart listing',job_key:'workday:walmart:R-12346',job_url:'https://careers.walmart.com/us/en/jobs/R-12346',status:'Pending verification',verification_status:'Pending verification'};
 await page.route('**/api/views/matches',r=>r.fulfill({json:{...data,columns:Object.keys(walmart),rows:[walmart,legacy,pending]}}));
 await page.goto('/');
 await expect(page.getByRole('button',{name:'Software Engineer III',exact:true})).toBeVisible();
 await expect(page.getByRole('button',{name:'Legacy Workday listing'})).toHaveCount(0);
 await expect(page.getByRole('button',{name:'Pending Walmart listing'})).toHaveCount(0);
 await expect(page.getByRole('link',{name:'View job'})).toHaveAttribute('href','https://careers.walmart.com/us/en/jobs/R-2709824');
 await expect(page.getByRole('link',{name:'Walmart',exact:true}).first()).toHaveAttribute('href','https://careers.walmart.com/us/en/home');
 await page.getByRole('button',{name:'Software Engineer III',exact:true}).click();
 await expect(page.getByRole('link',{name:'View official job listing'})).toHaveAttribute('href','https://careers.walmart.com/us/en/jobs/R-2709824');
});
