import React from 'react';
import {backendLabel,stateLabels,type SyncInfo,type Backend} from './data-status';

export default function DataStatus({sync,data}:{sync:SyncInfo|null;data:{source?:string;transport?:Backend;updated_at:string}|null}){
 const state=sync?.state;
 return <section className="datastatus" aria-label="Data freshness and backend status">
  <div className="datastatusline">
   <span className="syncbadge" data-state={state||'unknown'}>{state?stateLabels[state]:'Checking sync status…'}</span>
   <small>{sync?.lastSnapshotAt?'Last successful database snapshot: '+new Date(sync.lastSnapshotAt).toLocaleString():'Database snapshot time unavailable'}</small>
  </div>
  {data&&<div className="datastatusline"><small>Last data response: {backendLabel(data.transport)} · {data.source==='postgresql'?'PostgreSQL mirror':data.source==='sheets'?'Google Sheets':'Unknown source'}</small></div>}
  <small>Snapshot time is not employer posting time.</small>
 </section>;
}
