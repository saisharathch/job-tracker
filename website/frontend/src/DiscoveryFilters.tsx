import React from 'react';
import {CalendarDays,CheckCircle2,SlidersHorizontal,Sparkles,ShieldCheck,X} from 'lucide-react';
import {countReportFilters,emptyReportFilters,type ReportFilters} from './discovery-filters';
type Props={view:string;value:ReportFilters;onChange:(value:ReportFilters)=>void;};
export default function DiscoveryFilters({view,value,onChange}:Props){
 const count=countReportFilters(value), scoreName=view==='saved'?'Resume fit':'Match score';
 const update=<K extends keyof ReportFilters>(key:K,next:ReportFilters[K])=>onChange({...value,[key]:next});
 return <section className="report-filters" aria-label="Quick discovery filters">
  <span className="quick-label"><SlidersHorizontal size={16} aria-hidden="true"/> Quick filters</span>
  <label className="quick-select"><CalendarDays size={15} aria-hidden="true"/><select aria-label="Posting date" value={value.postedDays} onChange={e=>update('postedDays',Number(e.target.value))}><option value={0}>Any posting date</option><option value={1}>Posted today</option><option value={7}>Last 7 days</option><option value={14}>Last 14 days</option><option value={30}>Last 30 days</option></select></label>
  <button aria-pressed={value.minScore===80} onClick={()=>update('minScore',value.minScore===80?0:80)}><Sparkles size={15} aria-hidden="true"/>{view==='saved'?'80%+ resume fit':'80+ match score'}</button>
  <button aria-pressed={value.activeOnly} onClick={()=>update('activeOnly',!value.activeOnly)}><CheckCircle2 size={15} aria-hidden="true"/>Marked active</button>
  <button aria-pressed={value.sponsorshipOnly} onClick={()=>update('sponsorshipOnly',!value.sponsorshipOnly)}><ShieldCheck size={15} aria-hidden="true"/>Sponsorship stated</button>
  {count>0&&<button className="reset-quick" onClick={()=>onChange(emptyReportFilters)}><X size={15} aria-hidden="true"/>Reset {count} {count===1?'filter':'filters'}</button>}
  <small className="quick-hint">{value.postedDays?'Posting dates use UTC; unknown or future dates are excluded. ':''}{value.minScore?scoreName+' uses stored evidence, not a hiring probability. ':''}{value.activeOnly||value.sponsorshipOnly?'Confirm status and sponsorship on the official listing.':''}</small>
 </section>
}
