import test from 'node:test';
import assert from 'node:assert/strict';
import {selectedJob,sameJob,skillPreview,statusTone,displayPostingDate,readPreference} from '../src/workspace-ui.ts';
const a={job_key:'1',company:'A'},b={job_key:'2',company:'B'};
test('desktop selects the first visible job, mobile never auto-opens a detail',()=>{
 assert.equal(selectedJob([a,b],null,true,false,false),a);
 assert.equal(selectedJob([a,b],null,false,false,false),null);
 assert.equal(selectedJob([a,b],null,true,true,false),null);
 assert.equal(selectedJob([a,b],null,true,false,true),null);
});
test('selection uses the current page row and cannot match another company',()=>{
 assert.equal(selectedJob([a,b],{...b},true,false,false),b);
 assert.equal(selectedJob([a],b,true,false,false),a);
 assert.equal(sameJob(a,{job_key:'1',company:'B'}),false);
 assert.equal(selectedJob([a],b,false,false,false),b);
});
test('skill chips preserve slash names, remove duplicates and count overflow',()=>{
 assert.deepEqual(skillPreview('Python, SQL/DB|Python; Java; React',2),{visible:['Python','SQL/DB'],remaining:2});
 assert.deepEqual(skillPreview(''),{visible:[],remaining:0});
 assert.equal(statusTone('Pending verification'),'attention');
 assert.equal(statusTone('Active'),'positive');
 assert.equal(displayPostingDate('2026-12-08'),'Dec 8, 2026');
 assert.equal(displayPostingDate('2026-02-30'),'2026-02-30');
 assert.equal(readPreference('test-pref','list',['list','grid']),'list');
});
