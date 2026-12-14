import {test,expect} from "@playwright/test";
const origin="http://127.0.0.1:4174";
// Replace only the separately loaded provider adapter. No real credentials or provider requests.
const fake=`
export function accountClient(){
 let observer=()=>{};
 const current=()=>sessionStorage.getItem("fake-signed-in")?{uid:"fixture",email:"fixture@example.com"}:null;
 return {observe(next){observer=next;queueMicrotask(()=>next(current()));return ()=>{};},
 async login(){if(sessionStorage.getItem("fake-blocked"))throw {code:"auth/popup-blocked",message:"private diagnostics"};
 sessionStorage.setItem("fake-signed-in","1");observer(current());},
 async logout(){sessionStorage.removeItem("fake-signed-in");observer(null);}};
}`;
test("guest browsing, opt-in loading, sign in, reload and logout on a narrow screen",async({page})=>{
 const requests=[];
 page.on("request",r=>requests.push(r.url()));
 await page.route("**/assets/auth-client-*.js",r=>r.fulfill({contentType:"application/javascript",body:fake}));
 await page.setViewportSize({width:320,height:700});
 await page.goto(origin);
 await expect(page.getByRole("heading",{name:"Official company career pages"})).toBeVisible();
 await expect(page.getByRole("button",{name:"Sign in with Google"})).toBeVisible();
 expect(requests.every(url=>url.startsWith(origin+"/")&&!url.includes("auth-client-"))).toBe(true);
 await page.getByRole("button",{name:"Sign in with Google"}).click();
 await expect(page.getByRole("button",{name:"Continue with Google"})).toBeEnabled();
 await page.getByRole("button",{name:"Continue with Google"}).click();
 await page.getByRole("button",{name:"Account menu"}).click();
 await expect(page.getByText("fixture@example.com")).toBeVisible();
 await page.reload();
 await page.getByRole("button",{name:"Account menu"}).click();
 await expect(page.getByText("fixture@example.com")).toBeVisible();
 await page.getByRole("button",{name:"Sign out"}).click();
 await expect(page.getByRole("button",{name:"Sign in with Google"})).toBeVisible();
 await expect(page.getByText("fixture@example.com")).toHaveCount(0);
 await page.reload();
 await expect(page.getByRole("button",{name:"Sign in with Google"})).toBeVisible();
 await page.getByRole("textbox",{name:"Find a company"}).fill("Walmart");
 await expect(page.getByRole("link",{name:"Walmart",exact:true})).toBeVisible();
 expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
 expect(requests.every(url=>url.startsWith(origin+"/"))).toBe(true);
});
test("failed popup does not block browsing or expose provider diagnostics",async({page})=>{
 await page.route("**/assets/auth-client-*.js",r=>r.fulfill({contentType:"application/javascript",body:fake}));
 await page.goto(origin);
 await page.evaluate(()=>sessionStorage.setItem("fake-blocked","1"));
 await page.getByRole("button",{name:"Sign in with Google"}).click();
 await page.getByRole("button",{name:"Continue with Google"}).click();
 await expect(page.getByText("Allow the Google sign-in pop-up in your browser and try again.")).toBeVisible();
 await expect(page.getByText("private diagnostics")).toHaveCount(0);
 await page.getByRole("button",{name:"Continue as guest"}).click();
 await expect(page.getByRole("button",{name:"Sign in with Google"})).toBeVisible();
 await expect(page.getByRole("heading",{name:"Official company career pages"})).toBeVisible();
});
