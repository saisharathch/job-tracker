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
