import test from "node:test";
import assert from "node:assert/strict";
import {matchesSponsorship,sponsorshipFilter,sponsorshipEvidence,sponsorshipLabel,SPONSORSHIP_OPTIONS} from "../public-board/src/sponsorship.ts";
import {filterJobs,readFilters,initialFilters} from "../public-board/src/model.ts";
const values=["stated","unavailable","",undefined];
test("three evidence categories, all option and exact filter",()=>{
  assert.equal(SPONSORSHIP_OPTIONS.length,4);
  assert.deepEqual(values.map(v=>matchesSponsorship(v,"stated")),[true,false,false,false]);
  assert.deepEqual(values.map(v=>matchesSponsorship(v,"unavailable")),[false,true,false,false]);
  assert.deepEqual(values.map(v=>matchesSponsorship(v,"unknown")),[false,false,true,true]);
  assert.ok(values.every(v=>matchesSponsorship(v,"")));
});
test("legacy stored true boolean maps to stated without overriding explicit selection",()=>{
  assert.equal(sponsorshipFilter(undefined,true),"stated");
  assert.equal(readFilters({sponsored:true}).sponsorshipFilter,"stated");
  assert.equal(readFilters({sponsored:true,sponsorshipFilter:""}).sponsorshipFilter,"");
  assert.equal(readFilters({sponsorshipFilter:"unknown"}).sponsorshipFilter,"unknown");
  assert.equal(readFilters({sponsorshipFilter:"guaranteed"}).sponsorshipFilter,"");
  assert.equal(readFilters(initialFilters).sponsorshipFilter,"");
});
test("categorical wording does not promise eligibility",()=>{
  assert.equal(sponsorshipEvidence(undefined),"unknown");
  assert.match(sponsorshipLabel(undefined,true),/Unconfirmed/);
  assert.match(sponsorshipLabel("stated",true),/confirm role and visa eligibility/);
  assert.match(sponsorshipLabel("unavailable"),/No sponsorship stated/);
});
test("public model applies sponsorship along with other filters",()=>{
  const row={title:"Software Engineer",company:"Example",location:"US",employment_type:"full-time",salary:"",remote:false,posted_date:"2026-12-25",skills:[]};
  const jobs=values.map((sponsorship,i)=>({...row,id:String(i),sponsorship}));
  const now=Date.parse("2026-12-25");
  assert.equal(filterJobs(jobs,{...initialFilters,sponsorshipFilter:"unknown"},new Set(),now).length,2);
  assert.equal(filterJobs(jobs,{...initialFilters,sponsorshipFilter:"stated",company:"Other"},new Set(),now).length,0);
  assert.equal(filterJobs(jobs,{...initialFilters,sponsorshipFilter:"unavailable"},new Set(),now).length,1);
});
