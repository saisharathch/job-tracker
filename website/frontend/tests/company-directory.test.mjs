import {test} from 'node:test';
import assert from 'node:assert/strict';
import {nextWindow} from '../src/company-directory.ts';
test('direct / indexed windows use UTC minute 17, including day rollover',()=>{
 assert.equal(nextWindow('direct',new Date('2026-12-09T15:18:00Z')),'2026-12-09T18:17:00.000Z');
 assert.equal(nextWindow('indexed',new Date('2026-12-09T18:18:00Z')),'2026-12-10T00:17:00.000Z');
 assert.equal(nextWindow('direct+indexed',new Date('2026-12-09T15:00:00Z')),'2026-12-09T15:17:00.000Z');
 assert.equal(nextWindow('',new Date()),null);
});
