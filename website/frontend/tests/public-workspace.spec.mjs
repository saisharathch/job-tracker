import {test,expect} from "@playwright/test";
const provider=`export function accountClient(){let listener=()=>{};return {
 observe(next){listener=next;queueMicrotask(()=>next(null));return ()=>{};},
 async login(){const uid=sessionStorage.getItem("mock-next")||"alice";listener({uid,email:uid+"@example.test",name:uid});},
 async logout(){listener(null);}
};}`;
const workspace=`export function workspaceClient(uid){
 const key="mock-workspace-"+uid;
 const get=()=>JSON.parse(sessionStorage.getItem(key)||'{"profile":{"name":"","role":"","location":"","skills":""},"companies":[],"jobs":[],"applications":[]}');
 const change=fn=>{let data=get();fn(data);sessionStorage.setItem(key,JSON.stringify(data));};
 return {async load(){return get();},async bookmark(kind,id,on){change(x=>{x[kind]=on?[...new Set([...x[kind],id])]:x[kind].filter(v=>v!==id);});},
 async profile(profile){change(x=>x.profile=profile);},async application(id,value){change(x=>x.applications=[...x.applications.filter(a=>a.id!==id),{...value,id}]);},async removeApplication(id){change(x=>x.applications=x.applications.filter(a=>a.id!==id));}};
}`;
test("signed-in workspace saves company, profile and application; another account sees none",async({page})=>{
 await page.route("**/assets/auth-client-*.js",r=>r.fulfill({contentType:"application/javascript",body:provider}));
 await page.route("**/assets/workspace-client-*.js",r=>r.fulfill({contentType:"application/javascript",body:workspace}));
 await page.goto("/");
 await page.getByRole("button",{name:"Sign in with Google"}).click();
 await page.getByRole("button",{name:"Continue with Google"}).click();
 await page.getByRole("button",{name:"Save company Walmart"}).click();
 await expect(page.getByRole("button",{name:"Remove saved company Walmart"})).toBeVisible();
 const dashboard=async()=>{await page.getByRole("button",{name:"Account menu"}).click();await page.getByRole("button",{name:"My dashboard"}).click();};
 await dashboard();
 await page.getByLabel("Target role").fill("Engineer");
 await page.getByRole("button",{name:"Save preferences"}).click();
 await expect(page.getByText("Preferences saved.")).toBeVisible();
 await page.getByRole("button",{name:"Applications",exact:true}).click();
 await page.getByRole("button",{name:"Add application"}).click();
 await page.getByLabel("Company",{exact:true}).fill("Example");
 await page.getByLabel("Job title").fill("Test engineer");
 await page.getByRole("button",{name:"Save application"}).click();
 await expect(page.getByText("Test engineer",{exact:true})).toBeVisible();
 await page.getByRole("button",{name:"Account menu"}).click();
 await page.getByRole("button",{name:"Sign out"}).click();
 await expect(page.getByText("Test engineer",{exact:true})).toHaveCount(0);
 await page.evaluate(()=>sessionStorage.setItem("mock-next","bob"));
 await page.getByRole("button",{name:"Sign in with Google"}).click();
 await page.getByRole("button",{name:"Continue with Google"}).click();
 await dashboard();
 await expect(page.getByLabel("Target role")).toHaveValue("");
 await page.getByRole("button",{name:"Applications",exact:true}).click();
 await expect(page.getByText("No applications yet.",{exact:false})).toBeVisible();
});
