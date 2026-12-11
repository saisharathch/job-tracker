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
 await expect(page.getByText("Individual job listings are not published yet. Browse the official company career pages for openings.",{exact:true})).toBeVisible();
 await page.getByRole("button",{name:"Browse company careers",exact:true}).click();
 await expect(page.getByRole("heading",{name:"Official company career pages"})).toBeVisible();
 await page.getByRole("textbox",{name:"Find a company"}).fill("Walmart");
 await expect(page.getByRole("link",{name:"Walmart",exact:true})).toHaveAttribute("href","https://careers.walmart.com/us/en/home");
 await expect(page.getByRole("link",{name:"View job"})).toHaveCount(0);
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 expect(requests.every(url=>url.startsWith(origin+"/"))).toBe(true);
});
