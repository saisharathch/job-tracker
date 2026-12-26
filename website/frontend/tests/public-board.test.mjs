import test from "node:test";
import assert from "node:assert/strict";
import {parseSnapshot,freshJobs,inventoryStatus,filterJobs,compactLocation,preferenceTerms,matchingTerms,orderJobs,workplace,salaryRange,readFilters,jobIdFromHash} from "../public-board/src/model.ts";
import {employers,searchEmployers,companySlug,companyPage,companyBookmarks,directoryQuery} from "../public-board/src/directory.ts";
const now=Date.parse("2026-12-10T15:00:00Z");
const job={id:"a".repeat(32), company:"Example",title:"Software Engineer",location:"Chicago, IL",
  posted_date:"2026-12-09",last_seen_at:"2026-12-10T13:00:00Z",job_url:"https://careers.example.com/jobs/123",
  careers_url:"https://careers.example.com/",remote:true,employment_type:"full-time",salary:"$100,000/year"};
const snapshot={version:1,generated_at:"2026-12-10T14:00:00Z",jobs:[job]};
const filters={search:"",company:"",remote:false,type:"",salary:false,days:"",saved:false};
test("placeholder and current public snapshot",()=>{
  assert.deepEqual(freshJobs(parseSnapshot({version:1,generated_at:null,jobs:[]}),now),[]);
  assert.deepEqual(freshJobs(parseSnapshot(snapshot),now),[job]);
});
test("stale and future listing or snapshot excluded",()=>{
  assert.deepEqual(freshJobs(snapshot,now+9*3600000),[]);
  assert.deepEqual(freshJobs({...snapshot,generated_at:"2026-12-10T16:00:00Z"},now),[]);
  assert.deepEqual(freshJobs({...snapshot,jobs:[{...job,last_seen_at:"2026-12-10T01:00:00Z"}]},now),[]);
  assert.deepEqual(freshJobs({...snapshot,jobs:[{...job,posted_date:"2026-11-10"}]},now),[]);
});
test("reject malformed or private fields and unsafe links",()=>{
  for(const patch of [{notes:"private"},{job_url:"javascript:alert(1)"},{job_url:"https://user@evil.example/jobs/1"},{job_url:"https://example.com/?token=x"},{id:"private"}]){
    assert.throws(()=>parseSnapshot({...snapshot,jobs:[{...job,...patch}]}));
  }
  assert.throws(()=>parseSnapshot({...snapshot,jobs:[job,job]}));
});
test("combined filters and local bookmarks",()=>{
  const saved=new Set([job.id]);
  assert.equal(filterJobs([job],{...filters,search:"software chicago",remote:true,salary:true,type:"full-time",saved:true},saved,now).length,1);
  assert.equal(filterJobs([job],{...filters,days:"1"},saved,now).length,0);
  assert.equal(filterJobs([job],{...filters,saved:true},new Set(),now).length,0);
});

test("company directory remains independent of the snapshot",()=>{
  assert.equal(employers.length,50);
  assert.ok(searchEmployers("","Financial technology").length>0);
  assert.equal(searchEmployers("WALMART")[0].url,"https://careers.walmart.com/us/en/home");
  assert.ok(employers.every(e=>new URL(e.url).protocol==="https:"));
});
test("compact locations without losing mixed-location evidence",()=>{
  assert.equal(compactLocation("Work at Home, Texas, United States; Work at Home, Ohio, United States; Remote, USA",true),"Remote · United States");
  assert.equal(compactLocation("Austin; Chicago; Toronto",true),"Austin · Chicago +1 locations");
  assert.equal(compactLocation("Austin; Austin",false),"Austin");
});
test("title-only keyword relevance is deterministic and does not rank substrings",()=>{
  const terms=preferenceTerms("react, Java, JAVA");
  const frontend={...job,id:"b".repeat(32),title:"React Engineer"};
  const javaScript={...job,id:"c".repeat(32),title:"JavaScript Engineer"};
  assert.deepEqual(matchingTerms(frontend,terms),["react"]);
  assert.deepEqual(matchingTerms(javaScript,terms),[]);
  assert.equal(orderJobs([job,frontend,javaScript],"relevant",terms)[0].id,frontend.id);
});
test("invalid calendar dates and extra root properties fail closed",()=>{
  assert.throws(()=>parseSnapshot({...snapshot,private:"data"}));
  assert.throws(()=>parseSnapshot({...snapshot,jobs:[{...job,posted_date:"2026-02-30"}]}));
});

test("v2 evidence is categorical, search and filters use known values only",()=>{
  const extended={...job,skills:["Java","React"],sponsorship:"stated",level:"Senior"};
  const v2={...snapshot,version:2,jobs:[extended]};
  assert.deepEqual(parseSnapshot(v2),v2);
  assert.equal(filterJobs([extended],{...filters,search:"react",skill:"React",level:"Senior",sponsored:true,minPay:"90000",payPeriod:"year"},new Set(),now).length,1);
  assert.equal(filterJobs([job],{...filters,sponsored:true},new Set(),now).length,0);
  assert.equal(filterJobs([extended],{...filters,minPay:"80",payPeriod:"hour"},new Set(),now).length,0);
  assert.throws(()=>parseSnapshot({...v2,jobs:[{...extended,skills:["private notes"]}]}));
  assert.throws(()=>parseSnapshot({...v2,jobs:[{...extended,level:"private"}]}));
  assert.throws(()=>parseSnapshot({...v2,jobs:[{...extended,sponsorship:"maybe"}]}));
});
test("unknown workplace stays unknown, salary periods do not mix",()=>{
  assert.equal(workplace({...job,remote:false}),"unknown");
  assert.equal(workplace({...job,remote:false,location:"Chicago (On-site)"}),"onsite");
  assert.equal(workplace({...job,location:"Chicago (Hybrid)"}),"hybrid");
  assert.equal(workplace({...job,location:"On-site"}),"unknown");
  assert.deepEqual(salaryRange("$100k – $150k/year"),{low:100000,high:150000,period:"year"});
  assert.deepEqual(salaryRange("$60 - $85/hour"),{low:60,high:85,period:"hour"});
  for(const value of ["$120k","$5,00/year","$150k - $100k/year","$0/hr"])assert.equal(salaryRange(value),null);
});
test("stored search and shared ID are bounded and allowlisted",()=>{
  const restored=readFilters({search:"x".repeat(300),company:"Example",skill:"React",level:"private",days:"99",minPay:"x",saved:true});
  assert.equal(restored.search.length,160);
  assert.equal(restored.skill,"React");
  assert.equal(restored.level,"");
  assert.equal(restored.days,"");
  assert.equal(restored.minPay,"");
  assert.equal(restored.saved,false);
  assert.equal(jobIdFromHash("#job="+job.id),job.id);
  assert.equal(jobIdFromHash("#job=<script>"),"");
});

test("company URLs and bookmark storage are stable and bounded to catalog",()=>{
 const slugs=employers.map(e=>companySlug(e.name));
 assert.equal(new Set(slugs).size,50);
 assert.equal(companyPage("Hims & Hers"),"/companies/hims-and-hers/");
 assert.equal(companyPage("Lowe's"),"/companies/lowes/");
 assert.deepEqual(companyBookmarks(["walmart","walmart","invalid",42]),["walmart"]);
 assert.deepEqual(directoryQuery("?view=companies&company=walmart"),{view:"companies",search:"Walmart",category:""});
 assert.equal(directoryQuery("?company=invalid&industry=invalid").category,"");
});

test("inventory status never treats unpublished, stale, or empty listings as employer vacancy counts",()=>{
 assert.equal(inventoryStatus(null,now).state,"loading");
 assert.equal(inventoryStatus(null,now,true).state,"unavailable");
 assert.equal(inventoryStatus({version:1,generated_at:null,jobs:[]},now).state,"unpublished");
 assert.deepEqual(inventoryStatus(snapshot,now),{state:"current",jobs:1,companies:1});
 assert.equal(inventoryStatus(snapshot,now+9*3600000).state,"unavailable");
 assert.equal(inventoryStatus({...snapshot,generated_at:"2026-12-10T16:00:00Z"},now).state,"unavailable");
 assert.deepEqual(inventoryStatus({...snapshot,jobs:[]},now),{state:"empty",jobs:0,companies:0});
 assert.equal(inventoryStatus({...snapshot,jobs:[{...job,last_seen_at:"2026-12-10T01:00:00Z"}]},now).state,"empty");
});
