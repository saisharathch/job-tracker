import React,{useEffect,useMemo,useState} from 'react';
import {Building2,CalendarClock,ChevronLeft,ChevronRight,SearchX} from 'lucide-react';
import CompanyMark from './CompanyMark';
import CompanyLink from './CompanyLink';
import {nextWindow} from './company-directory';

type Row=Record<string,string>;
const PAGE_SIZE=24;
const states=['Monitoring','Indexed target','Candidate','Disabled'];
function count(value:string|undefined){
 return value!==undefined&&value!==''&&Number.isFinite(Number(value))?Number(value).toLocaleString():'—';
}
function dateLabel(value:string|undefined){
 if(!value)return 'Not recorded';
 const date=new Date(value);
 return Number.isFinite(date.getTime())?date.toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'}):'Not recorded';
}
export default function CompanyDirectory({rows,query,onBrowse}:{rows:Row[];query:string;onBrowse:(company:string)=>void}){
 const [state,setState]=useState(''),[sort,setSort]=useState('monitoring'),[page,setPage]=useState(0);
 useEffect(()=>setPage(0),[query]);
 const now=new Date();
 const filtered=useMemo(()=>{
  const terms=query.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const priority=(r:Row)=>states.indexOf(r.monitoring);
  return rows.filter(r=>(!state||r.monitoring===state)&&terms.every(t=>[r.company,r.source,r.monitoring,r.source_status].join(' ').toLowerCase().includes(t)))
   .sort((a,b)=>sort==='jobs'?(Number(b.available_jobs||-1)-Number(a.available_jobs||-1))||a.company.localeCompare(b.company):
    sort==='new'?(Number(b.new_24h||-1)-Number(a.new_24h||-1))||a.company.localeCompare(b.company):
    sort==='name'?a.company.localeCompare(b.company):priority(a)-priority(b)||a.company.localeCompare(b.company));
 },[rows,query,state,sort]);
 const pages=Math.max(1,Math.ceil(filtered.length/PAGE_SIZE)),activePage=Math.min(page,pages-1);
 const metrics=[['Monitoring',rows.filter(r=>r.monitoring==='Monitoring').length],['Indexed targets',rows.filter(r=>r.monitoring==='Indexed target').length],
  ['Awaiting verification',rows.filter(r=>r.monitoring==='Candidate').length],['Disabled',rows.filter(r=>r.monitoring==='Disabled').length]];
 return <section className="company-directory" aria-label="Company directory">
  <div className="directory-metrics">{metrics.map(([label,value])=><div key={label}><small>{label}</small><strong>{value}</strong></div>)}</div>
  <div className="directory-toolbar"><div><Building2 size={20} aria-hidden="true"/><strong>{filtered.length} companies</strong></div>
   <label><span>Monitoring status</span><select value={state} onChange={e=>{setState(e.target.value);setPage(0)}}><option value="">All companies</option>{states.map(s=><option key={s}>{s}</option>)}</select></label>
   <label><span>Sort by</span><select value={sort} onChange={e=>{setSort(e.target.value);setPage(0)}}><option value="monitoring">Monitoring first</option><option value="name">Company A–Z</option><option value="jobs">Most available jobs</option><option value="new">Most new jobs</option></select></label>
  </div>
  <p className="directory-note">Counts reflect eligible, unapplied jobs from the latest completed directory refresh ({dateLabel(rows[0]?.reported_at)}). New jobs are first discovered in the preceding 24 hours, not necessarily posted then. Indexed searches rotate within the free API quota.</p>
  {!filtered.length?<div className="empty empty-state"><SearchX size={28}/><strong>No matching companies</strong><span>Try a different search or monitoring status.</span></div>:<div className="directory-grid">
   {filtered.slice(activePage*PAGE_SIZE,(activePage+1)*PAGE_SIZE).map(row=>{
    const next=nextWindow(row.schedule,now);
    const attempt=new Date(row.last_attempt||'');
    const stale=Number.isFinite(attempt.getTime())&&now.getTime()-attempt.getTime()>((row.schedule==='indexed'?48:9)*60*60*1000);
    return <article className="directory-card" key={row.company}>
     <div className="directory-card-head"><CompanyMark company={row.company}/><div><h2><CompanyLink company={row.company} careersUrl={row.careers_url}/></h2><small>{row.source}</small></div></div>
     <div className="directory-badges"><span className={'directory-badge '+(row.monitoring==='Monitoring'?'directory-active':'')}>{row.monitoring}</span><span className="directory-badge">{row.source_status}</span>{stale&&['Monitoring','Indexed target'].includes(row.monitoring)&&<span className="directory-badge">Older search evidence</span>}</div>
     <div className="directory-job-counts"><div><small>Available</small><strong>{count(row.available_jobs)}</strong></div><div><small>New / 24h</small><strong>{count(row.new_24h)}</strong></div><div><small>Pending verification</small><strong>{count(row.pending_verification)}</strong></div></div>
     <dl className="directory-dates"><div><dt>Last attempt</dt><dd>{dateLabel(row.last_attempt)}</dd></div><div><dt>Last successful search</dt><dd>{dateLabel(row.last_success)}</dd></div><div><dt><CalendarClock size={14} aria-hidden="true"/> Next {row.schedule==='indexed'?'indexed window':'scheduled run'}</dt><dd>{next?dateLabel(next):'Not scheduled'}</dd></div></dl>
     {row.schedule==='direct+indexed'&&<small>Indexed discovery also runs every 6 hours.</small>}
     {row.monitoring==='Candidate'&&<small>Career-board identity and extraction must be verified before monitoring.</small>}
     {row.monitoring==='Monitoring'&&Number(row.available_jobs)>0&&<button className="directory-browse" onClick={()=>onBrowse(row.company)}>Browse company jobs <ChevronRight size={16}/></button>}
    </article>;
   })}
  </div>}
  {pages>1&&<footer className="pagination"><button disabled={activePage===0} onClick={()=>setPage(activePage-1)}><ChevronLeft size={17}/> Previous</button><span>Page {activePage+1} of {pages}</span><button disabled={activePage+1>=pages} onClick={()=>setPage(activePage+1)}>Next <ChevronRight size={17}/></button></footer>}
 </section>;
}
