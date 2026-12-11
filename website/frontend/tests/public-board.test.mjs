import test from "node:test";
import assert from "node:assert/strict";
import {parseSnapshot,freshJobs,filterJobs,compactLocation,preferenceTerms,matchingTerms,orderJobs} from "../public-board/src/model.ts";
import {employers,searchEmployers} from "../public-board/src/directory.ts";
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
  assert.equal(employers.length,15);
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
