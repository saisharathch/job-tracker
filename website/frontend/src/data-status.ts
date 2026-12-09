export type Backend='edge'|'render'|'unknown';
export type MirrorState='current'|'aging'|'stale'|'invalidated'|'no_snapshot'|'not_configured'|'unavailable'|'unknown';
export type SyncInfo={lastSnapshotAt:string|null;state:MirrorState;backend:Backend};
const states=new Set<MirrorState>(['current','aging','stale','invalidated','no_snapshot','not_configured','unavailable','unknown']);
export function readBackend(value:string|null):Backend{
 return value==='edge'||value==='render'?value:'unknown';
}
export function parseSyncInfo(value:unknown,backend:Backend):SyncInfo{
 const input=value&&typeof value==='object'?value as Record<string,unknown>:{};
 const stamp=typeof input.last_snapshot_at==='string'&&Number.isFinite(Date.parse(input.last_snapshot_at))?input.last_snapshot_at:null;
 const state=states.has(input.mirror_status as MirrorState)?input.mirror_status as MirrorState:'unknown';
 return {lastSnapshotAt:stamp,state,backend};
}
export const stateLabels:Record<MirrorState,string>={
 current:'Snapshot current',aging:'Snapshot aging',stale:'Snapshot outdated',
 invalidated:'Snapshot invalidated',no_snapshot:'No snapshot yet',
 not_configured:'Database not configured',unavailable:'Sync status unavailable',unknown:'Sync status unknown'
};
export function backendLabel(backend:Backend|undefined){
 return backend==='edge'?'Cloudflare edge':backend==='render'?'Render':'Unknown';
}
