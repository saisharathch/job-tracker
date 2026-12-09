import test from 'node:test';
import assert from 'node:assert/strict';
import {readBackend,parseSyncInfo,stateLabels,backendLabel} from '../src/data-status.ts';
test('status and backend are explicit and not inferred from source',()=>{
 const stamp='2026-12-08T00:00:00Z';
 assert.deepEqual(parseSyncInfo({last_snapshot_at:stamp,mirror_status:'invalidated'},readBackend('edge')),
  {lastSnapshotAt:stamp,state:'invalidated',backend:'edge'});
 assert.equal(stateLabels.stale,'Snapshot outdated');
 assert.equal(backendLabel('render'),'Render');
});
test('malformed or legacy payloads do not imply freshness',()=>{
 assert.deepEqual(parseSyncInfo({last_snapshot_at:'bad',mirror_status:'surprise'},readBackend('unknown')),
  {lastSnapshotAt:null,state:'unknown',backend:'unknown'});
 assert.equal(parseSyncInfo(null,'unknown').state,'unknown');
 assert.equal(readBackend('postgresql'),'unknown');
});
