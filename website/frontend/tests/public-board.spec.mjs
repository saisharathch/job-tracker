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
 await expect(page.getByText("New listings are coming soon")).toBeVisible();
 await expect(page.getByRole("heading",{name:"Software Engineer"})).toHaveCount(0);
});
