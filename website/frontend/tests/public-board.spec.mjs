import {test,expect} from "@playwright/test";
const origin = "http://127.0.0.1:4174";
function fixture() {
 const now = new Date();
 return {version:1,generated_at:now.toISOString(),jobs:[{
  id:"a".repeat(32),company:"Example",title:"Software Engineer",location:"Chicago, IL",
  posted_date:now.toISOString().slice(0,10),last_seen_at:now.toISOString(),
  job_url:"https://careers.example.com/jobs/123",careers_url:"https://careers.example.com/",
  remote:true,employment_type:"full-time",salary:"$100,000/year"
 }]};
}
test("public catalog works without private API or sign-in on mobile",async({page})=>{
 const requests=[];
 page.on("request",r=>requests.push(r.url()));
 await page.route("**/jobs.json",r=>r.fulfill({json:fixture()}));
 await page.setViewportSize({width:320,height:700});
 await page.goto(origin);
 await expect(page.getByRole("heading",{name:"Software Engineer"})).toBeVisible();
 await expect(page.getByRole("link",{name:"View job"})).toHaveAttribute("href","https://careers.example.com/jobs/123");
 await page.getByRole("button",{name:"Save Software Engineer"}).click();
 await page.getByRole("button",{name:"Saved jobs"}).click();
 await expect(page.getByRole("heading",{name:"Software Engineer"})).toBeVisible();
 await page.reload();
 await expect(page.getByRole("button",{name:"Remove saved Software Engineer"})).toBeVisible();
 await page.getByRole("textbox",{name:"Search jobs"}).fill("nonexistent");
 await expect(page.getByText("No current jobs match your filters.")).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 expect(requests.every(url=>url.startsWith(origin+"/"))).toBe(true);
});
test("stale snapshots never show jobs",async({page})=>{
 const stale=fixture();stale.generated_at="2020-01-01T00:00:00Z";
 await page.route("**/jobs.json",r=>r.fulfill({json:stale}));
 await page.goto(origin);
 await expect(page.getByText("Explore employers directly",{exact:true})).toBeVisible();
 await expect(page.getByText("A current listing update is unavailable. Visit the official company pages in the meantime.",{exact:true})).toBeVisible();
 await expect(page.getByRole("link",{name:"View job"})).toHaveCount(0);
 await expect(page.getByRole("heading",{name:"Software Engineer"})).toHaveCount(0);
});

test("empty public snapshot offers official company careers without private API",async({page})=>{
 const requests=[];
 page.on("request",r=>requests.push(r.url()));
 await page.route("**/jobs.json",r=>r.fulfill({json:{version:1,generated_at:null,jobs:[]}}));
 await page.setViewportSize({width:320,height:700});
 await page.goto(origin);
 await expect(page.getByRole("heading",{name:"Explore company careers."})).toBeVisible();
 await expect(page.getByRole("heading",{name:"Official company career pages"})).toBeVisible();
 await expect(page.getByRole("button",{name:"Sign in with Google"})).toHaveCount(0);
 await page.getByRole("textbox",{name:"Find a company"}).fill("Walmart");
 await expect(page.getByRole("link",{name:"Walmart",exact:true})).toHaveAttribute("href","https://careers.walmart.com/us/en/home");
 await expect(page.getByRole("link",{name:"View job"})).toHaveCount(0);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 expect(requests.every(url=>url.startsWith(origin+"/"))).toBe(true);
});

test("v2 search filters, details, local preferences and theme work on mobile",async({page})=>{
 const data=fixture();data.version=2;Object.assign(data.jobs[0],{skills:["React","Java"],sponsorship:"stated",level:"Senior"});
 await page.route("**/jobs.json",r=>r.fulfill({json:data}));
 await page.setViewportSize({width:375,height:760});
 await page.emulateMedia({colorScheme:"light"});
 await page.goto(origin);
 await expect(page.getByRole("heading",{name:"Software Engineer"})).toBeVisible();
 await page.getByRole("textbox",{name:"Search jobs"}).fill("React");
 await page.getByRole("button",{name:"More filters"}).click();
 // The visible label wraps the native select, whose option text is included
 // by exact label-text matching. Use its actual accessible combobox name.
 const employment=page.getByRole("combobox",{name:"Employment type",exact:true});
 await expect(employment).toBeVisible();
 await employment.selectOption("full-time");
 await expect(employment).toHaveValue("full-time");
 await page.getByRole("combobox",{name:"Visa sponsorship evidence"}).selectOption("stated");
 await page.getByRole("button",{name:"Save search",exact:true}).click();
 await page.getByRole("button",{name:"Software Engineer",exact:true}).click();
 await expect(page.getByRole("region",{name:"Job details"})).toContainText("Available (stated");
 await expect(page).toHaveURL(/#job=a{32}$/);
 await page.reload();
 await expect(page.getByRole("region",{name:"Job details"})).toContainText("React, Java");
 await page.getByRole("button",{name:"Close job details"}).click();
 await page.getByRole("button",{name:"Recently viewed",exact:true}).click();
 await expect(page.getByRole("heading",{name:"Software Engineer"})).toBeVisible();
 await page.getByRole("button",{name:"Use dark mode"}).click();
 await expect(page.locator("html")).toHaveAttribute("data-theme","dark");
 await page.reload();
 await expect(page.locator("html")).toHaveAttribute("data-theme","dark");
 await page.getByRole("button",{name:"More filters"}).click();
 await page.getByRole("button",{name:"Use saved search"}).click();
 await expect(page.getByRole("textbox",{name:"Search jobs"})).toHaveValue("React");
 await expect(page.getByRole("combobox",{name:"Employment type",exact:true})).toHaveValue("full-time");
 await expect(page.getByRole("combobox",{name:"Visa sponsorship evidence"})).toHaveValue("stated");
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
});
test("expired shared job cannot expose the listing",async({page})=>{
 const data=fixture();data.generated_at="2020-01-01T00:00:00Z";
 await page.route("**/jobs.json",r=>r.fulfill({json:data}));
 await page.goto(origin+"/#job="+data.jobs[0].id);
 await expect(page.getByText("This opportunity is no longer available here")).toBeVisible();
 await expect(page.getByRole("link",{name:"Official listing"})).toHaveCount(0);
});

test("company page is shareable and company bookmarks persist",async({page})=>{
 await page.route("**/jobs.json",r=>r.fulfill({json:{version:1,generated_at:null,jobs:[]}}));
 await page.setViewportSize({width:320,height:700});
 await page.goto(origin);
 await page.getByRole("textbox",{name:"Find a company"}).fill("Walmart");
 await page.getByRole("button",{name:"Save company Walmart"}).click();
 await page.reload();
 await page.getByRole("button",{name:"Saved companies (1)"}).click();
 await expect(page.getByRole("link",{name:"Walmart",exact:true})).toBeVisible();
 await page.getByRole("link",{name:"Walmart company page"}).click();
 await expect(page).toHaveURL(/\/companies\/walmart\/$/);
 await expect(page.getByRole("heading",{name:"Walmart careers",exact:true})).toBeVisible();
 await expect(page.getByRole("link",{name:"Visit official careers"})).toHaveAttribute("href","https://careers.walmart.com/us/en/home");
 await expect(page.locator('meta[name="robots"]')).toHaveAttribute("content","noindex,nofollow");
 await page.reload();
 await expect(page.getByRole("heading",{name:"Walmart careers",exact:true})).toBeVisible();
 await page.getByRole("link",{name:"Find and bookmark Walmart in the directory"}).click();
 await expect(page.getByRole("textbox",{name:"Find a company"})).toHaveValue("Walmart");
 await expect(page.getByRole("button",{name:"Remove saved company Walmart"})).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
});

test("visa sponsorship evidence distinguishes all categories without inferring eligibility",async({page})=>{
 const data=fixture();data.version=2;
 const base={...data.jobs[0],skills:[],level:""};
 data.jobs=[{...base,sponsorship:"stated"},{...base,id:"b".repeat(32),title:"Systems Engineer",sponsorship:""},
  {...base,id:"c".repeat(32),title:"Platform Engineer",sponsorship:"unavailable"}];
 await page.route("**/jobs.json",r=>r.fulfill({json:data}));
 await page.setViewportSize({width:375,height:760});
 await page.goto(origin);
 await expect(page.getByText("Sponsorship unconfirmed",{exact:true})).toBeVisible();
 await expect(page.getByText("No sponsorship stated",{exact:true})).toBeVisible();
 await page.getByRole("button",{name:"More filters"}).click();
 const filter=page.getByRole("combobox",{name:"Visa sponsorship evidence"});
 await filter.selectOption("unknown");
 await expect(page.getByRole("heading",{name:"Systems Engineer"})).toBeVisible();
 await expect(page.getByRole("heading",{name:"Software Engineer"})).toHaveCount(0);
 await filter.selectOption("unavailable");
 await expect(page.getByRole("heading",{name:"Platform Engineer"})).toBeVisible();
 await filter.selectOption("stated");
 await expect(page.getByRole("heading",{name:"Software Engineer"})).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
});
