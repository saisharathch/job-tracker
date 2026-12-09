import React from 'react';
import {MapPin,CalendarDays,ExternalLink,Bookmark,CheckCircle2,Columns3} from 'lucide-react';
import CompanyMark from './CompanyMark';
import CompanyLink from './CompanyLink';
import {displayPostingDate,skillPreview,statusTone,type JobRow} from './workspace-ui';
import {locationPreview} from './job-detail';
import {freshness} from './job-freshness';
import {verificationLabel} from './discovery-filters';

type Props={row:JobRow;active:boolean;score:React.ReactNode;status:string;listingUrl:string;onSelect:()=>void;onSave?:()=>void;onApply?:()=>void;onEdit?:()=>void;onCompare?:()=>void;compared?:boolean;compareDisabled?:boolean;disabled:boolean};
export default function JobCard({row,active,score,status,listingUrl,onSelect,onSave,onApply,onEdit,onCompare,compared,compareDisabled,disabled}:Props){
 const skills=skillPreview(row.tech_stack);
 const loc=row.location?locationPreview(row.location):null;
 const saved=row.tracking_status==='Interested';
 const date=displayPostingDate(row.posted_date);
 const verification=verificationLabel(row), evidence=freshness(row);
 return <article className={'job-card'+(active?' activejob':'')} aria-label={row.title||row.company||'Record'}>
  <div className="job-card-top">
   <CompanyMark company={row.company||''}/>
   <div className="job-card-copy"><button className="jobtitlebutton" aria-expanded={active} onClick={onSelect}>{row.title||row.company||'Record'}</button>
    {row.title&&row.company&&<div className="job-company"><CompanyLink company={row.company} careersUrl={row.careers_url}/></div>}
    {!row.title&&row.company&&<div className="job-company"><CompanyLink company={row.company} careersUrl={row.careers_url}/></div>}
    {loc&&<div className="job-location" title={row.location}><MapPin size={13} aria-hidden="true"/><span>{loc.text}{loc.remaining>0?' · +'+loc.remaining+' more':''}</span></div>}
   </div>
  </div>
  <div className="job-card-meta">
   {score&&<div className="job-score">{score}</div>}
   {status&&<span className="job-status" data-tone={statusTone(status)}><span aria-hidden="true"/>{status}</span>}
   {verification&&verification.toLowerCase()!==status.toLowerCase()&&<span className="job-verification">{verification}</span>}
   {date&&<span className="job-date"><CalendarDays size={13} aria-hidden="true"/>{date}</span>}
   {row.job_key&&evidence.tone!=='neutral'&&<span className="job-status" data-tone={evidence.tone}>{evidence.label}</span>}
   {row.employment_type?.trim()&&row.employment_type!=='unknown'&&<span className="job-status">{row.employment_type}</span>}
   {row.salary?.trim()&&<span className="job-salary" title={row.salary}>Pay: {row.salary.length>100?row.salary.slice(0,100)+'…':row.salary}</span>}
   {row.total_applications&&<span className="job-date">{row.total_applications} applications</span>}
  </div>
  {skills.visible.length>0&&<div className="job-skills" title={row.tech_stack}>{skills.visible.map(skill=><span key={skill}>{skill}</span>)}{skills.remaining>0&&<span>+{skills.remaining} more</span>}</div>}
  {(listingUrl||onSave||onApply||onEdit||onCompare)&&<div className="actions job-card-actions">
   {listingUrl&&<a className="applylink" href={listingUrl} target="_blank" rel="noopener noreferrer">View job <ExternalLink size={13} aria-hidden="true"/></a>}
   {onSave&&<button onClick={onSave} disabled={disabled} aria-pressed={saved}><Bookmark size={15} fill={saved?'currentColor':'none'} aria-hidden="true"/>{saved?'Unsave':'Save'}</button>}
   {onApply&&<button onClick={onApply} disabled={disabled}><CheckCircle2 size={15} aria-hidden="true"/>Mark applied</button>}
   {onCompare&&<button className="compare-toggle" onClick={onCompare} disabled={disabled||compareDisabled} aria-pressed={!!compared} aria-label={(compared?'Remove from comparison: ':'Compare: ')+(row.title||row.company||'job')} title={compareDisabled?'Remove a job from comparison first':undefined}><Columns3 size={15} aria-hidden="true"/>{compared?'Selected':'Compare'}</button>}
   {onEdit&&<button onClick={onEdit} disabled={disabled}>Edit</button>}
  </div>}
 </article>
}

