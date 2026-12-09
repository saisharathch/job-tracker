import React,{useMemo} from 'react';
import CompanyMark from './CompanyMark';
import CompanyLink from './CompanyLink';
import {applicationPlan,filterActions,utcToday,type ApplicationRow,type ActionKind,type ActionFilter} from './application-planner';

const labels:Record<ActionKind,string>={overdue:'Overdue follow-up',due:'Follow-up today',interview:'Upcoming interview','past-interview':'Review past interview',suggested:'Suggested follow-up',scheduled:'Scheduled follow-up'};
const filters:Record<ActionFilter,string>={attention:'Needs attention',interviews:'Interviews',followups:'Follow-ups',all:'All reminders'};
export default function ApplicationPlanner({rows,visible,onEdit,disabled,mode,setMode,limit,setLimit}:{rows:ApplicationRow[],visible:ApplicationRow[],onEdit:(row:ApplicationRow)=>void,disabled:boolean,mode:ActionFilter,setMode:(mode:ActionFilter)=>void,limit:number,setLimit:(limit:number)=>void}){
 const today=utcToday();
 const plan=useMemo(()=>applicationPlan(rows,today),[rows,today]);
 const matching=useMemo(()=>new Set(visible.map(r=>r.job_key)),[visible]);
 const actions=useMemo(()=>filterActions(plan.actions,mode,today).filter(a=>matching.has(a.row.job_key)),[plan,mode,today,matching]);
 const metrics=[['Active applications',plan.activeCount],['Follow-ups due / overdue',plan.due],['Interviews through next 7 days',plan.interviews7],['Suggested follow-ups',plan.suggested],['Applied in last 7 days',plan.applied7],['Applied in last 30 days',plan.applied30]];
 return <div className="planner">
  <section className="plannerpanel" aria-label="Application overview">
   <h2>Application overview</h2><small>All registered applications · UTC calendar: {today}</small>
   <div className="plannerstats">{metrics.map(([label,value])=><div key={label}><small>{label}</small><strong>{value}</strong></div>)}</div>
   <h3>Current pipeline</h3><div className="plannerpipeline">{Object.entries(plan.counts).map(([label,value])=><div key={label}><span>{label}</span><strong>{value}</strong></div>)}</div>
   <small>{plan.missing} applications have no valid application date; these are excluded from application-date activity counts. Pipeline counts reflect current status, not historical conversion rates.</small>
  </section>
  <section className="plannerpanel" aria-label="Application reminders">
   <h2>Your action queue</h2><small>In-app reminders only. Filter by company, status or search above. Rejected, accepted and withdrawn applications are excluded.</small>
   <div className="searchpresets" aria-label="Reminder types">{Object.entries(filters).map(([key,label])=><button key={key} aria-pressed={mode===key} onClick={()=>{setMode(key as ActionFilter);setLimit(20)}}>{label}</button>)}</div>
   <p className="resultcount">{actions.length} reminders{actions.length>limit?' · showing '+limit:''}</p>
   {!actions.length?<p className="empty">No reminders match this selection. Add dates from Applications to schedule reminders.</p>:<div className="plannerqueue">{actions.slice(0,limit).map(a=><article key={a.row.job_key+':'+a.kind}>
    <div className="plannerjob"><CompanyMark company={a.row.company||''}/><div><span className="plannerbadge" data-kind={a.kind}>{labels[a.kind]}</span><h3>{a.row.title||'Application'}</h3><small><CompanyLink company={a.row.company} careersUrl={a.row.careers_url}/>{[a.row.tracking_status,a.row.interview_stage].filter(Boolean).map((value,i)=><React.Fragment key={i}>{' · '}{value}</React.Fragment>)}</small><div className="plannerdate">{a.kind==='suggested'?'Suggested after ':''}{a.date}</div></div></div>
    <button disabled={disabled} onClick={()=>onEdit(a.row)}>Edit application</button>
   </article>)}</div>}
   {actions.length>limit&&<button onClick={()=>setLimit(limit+20)}>Show 20 more</button>}
   <small>Past interview dates stay in the queue until corrected or the interview stage is marked Completed. Suggested follow-ups appear after seven days for Applied jobs without a scheduled follow-up.</small>
  </section>
 </div>
}
