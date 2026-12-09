import test from 'node:test';
import assert from 'node:assert/strict';
import {analyticsSummary} from '../src/analytics-summary.ts';
test('application analytics skips the aggregate row when individual companies exist',()=>{
 const total={company:'All companies',total_applications:'9',applied:'5',interview:'4'};
 const a={company:'A',total_applications:'3',applied:'2',interview:'1',follow_ups_due:'1'};
 const b={company:'B',total_applications:'6',applied:'3',interview:'3',interviews_upcoming:'2'};
 const summary=analyticsSummary([total,a,b]);
 assert.equal(summary.total,9);
 assert.equal(summary.due,1);
 assert.equal(summary.upcoming,2);
 assert.deepEqual(summary.stages.slice(0,2),[{stage:'Applied',count:5},{stage:'Interview',count:4}]);
 assert.equal(analyticsSummary([total]).total,9);
 assert.equal(analyticsSummary([a]).total,3);
 assert.equal(analyticsSummary([]).total,0);
});
