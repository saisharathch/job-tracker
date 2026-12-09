import test from 'node:test';
import assert from 'node:assert/strict';
import {recentInsights} from '../handler.mjs';
test('insights enforce posting cut-off and explicit closure at read time',()=>{
 const rows=[{posted_date:'2026-11-10'},{posted_date:'2026-11-09'},{posted_date:'2026-12-09',verification_status:'Closed'},{posted_date:'2026-12-10'},{posted_date:'2026-02-30'}];
 assert.deepEqual(recentInsights({columns:['posted_date'],rows},new Date('2026-12-09')).rows,[rows[0]]);
});
