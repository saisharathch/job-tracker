import React,{useState} from 'react';
import {applicationPlan,dateValue,utcToday,type ApplicationRow} from './application-planner';
import {ProductivityPanel} from './Productivity';
import {importLeads,interviewCalendar,normalizeContact,normalizeLead,outreachDraft,readLocal,writeLocal,type Contact,type Lead} from './career-tools';

export default function CareerDashboard({account,rows,ready,onNavigate,onEdit}:{account:string;rows:ApplicationRow[];ready:boolean;onNavigate:(view:string)=>void;onEdit:(row:ApplicationRow)=>void}){
 const today=utcToday(),plan=applicationPlan(ready?rows:[],today);
 const [leads,setLeads]=useState<Lead[]>(()=>{const raw=readLocal<unknown>(account,'leads',[]);return Array.isArray(raw)?raw.map(normalizeLead).filter((l):l is Lead=>!!l).slice(0,100):[]});
 const [contacts,setContacts]=useState<Contact[]>(()=>{const raw=readLocal<unknown>(account,'contacts',[]);return Array.isArray(raw)?raw.map(normalizeContact).filter((c):c is Contact=>!!c).slice(0,50):[]});
 const [title,setTitle]=useState(''),[url,setUrl]=useState(''),[company,setCompany]=useState(''),[raw,setRaw]=useState(''),[name,setName]=useState(''),[employer,setEmployer]=useState(''),[link,setLink]=useState(''),[role,setRole]=useState(''),[draft,setDraft]=useState(''),[message,setMessage]=useState('');
 function saveLeads(next:Lead[]){try{writeLocal(account,'leads',next);setLeads(next);setMessage('External leads saved in this browser.')}catch{setMessage('Browser storage is unavailable; changes were not saved.')}}
 function saveContacts(next:Contact[]){try{writeLocal(account,'contacts',next);setContacts(next);setMessage('Contacts saved in this browser.')}catch{setMessage('Browser storage is unavailable; changes were not saved.')}}
 function downloadCalendar(){
  const u=URL.createObjectURL(new Blob([interviewCalendar(rows,today)],{type:'text/calendar;charset=utf-8'})),a=document.createElement('a');a.href=u;a.download='job-tracker-calendar.ics';document.body.appendChild(a);a.click();a.remove();window.setTimeout(()=>URL.revokeObjectURL(u),1000);
 }
 return <div className="career-dashboard">
  <section className="career-panel"><h2>Your career at a glance</h2><p>Plan the next action from your recorded applications, rather than estimated activity.</p>
   <div className="career-stats">{[['Open applications',plan.activeCount],['Follow-ups due',plan.due],['Interviews in next 7 days',plan.interviews7],['Applied in last 7 days',plan.applied7]].map(([label,n])=><div key={label}><small>{label}</small><strong>{ready?n:'—'}</strong></div>)}</div>
   <div className="actions"><button onClick={()=>onNavigate('matches')}>Find top matches</button><button onClick={()=>onNavigate('planner')}>Open planner</button><button onClick={()=>onNavigate('board')}>Application board</button></div>
  </section>
  <ProductivityPanel account={account} rows={rows} ready={ready}/>
  <section className="career-panel"><h2>Upcoming interviews &amp; activity</h2><p>Known application dates and scheduled actions, not a reconstructed status-change history.</p>
   <button disabled={!ready||!plan.actions.some(a=>['interview','scheduled','due','overdue'].includes(a.kind))} onClick={downloadCalendar}>Export dates to calendar (.ics)</button>
   <small>All-day dates; no interview time, location or attendee is assumed. Import the file into your calendar.</small>
   {ready?plan.actions.slice(0,12).map(a=><article className="career-item" key={a.row.job_key+':'+a.kind}><div><strong>{a.row.title} · {a.row.company}</strong><small>{a.date} · {a.kind.replaceAll('-',' ')}</small></div><button onClick={()=>onEdit(a.row)}>Edit</button></article>):<p>Loading application register…</p>}
   {ready&&!plan.actions.length&&<p>No recorded upcoming actions.</p>}
   <h3>Recent applications</h3>{ready&&rows.filter(r=>r.job_key&&dateValue(r.application_date)!==null&&r.application_date<=today).slice().sort((a,b)=>b.application_date.localeCompare(a.application_date)).slice(0,8).map(r=><article className="career-item" key={r.job_key}><div><strong>{r.title} · {r.company}</strong><small>{r.application_date} · Current status: {r.tracking_status||'Unknown'}</small></div><button onClick={()=>onEdit(r)}>Edit</button></article>)}
  </section>
  <section className="career-panel"><h2>Recruiter contacts &amp; outreach</h2><p>Manually add contacts you know. Templates are drafts; nothing is sent automatically.</p>
   <form className="career-form" onSubmit={e=>{e.preventDefault();const c=normalizeContact({name,company:employer,link});if(!c||contacts.length>=50){setMessage('Enter a name, company and optional valid link (up to 50 contacts).');return}saveContacts([...contacts,c]);setName('');setEmployer('');setLink('')}}>
    <label>Name<input required maxLength={100} value={name} onChange={e=>setName(e.target.value)}/></label><label>Company<input required maxLength={100} value={employer} onChange={e=>setEmployer(e.target.value)}/></label><label>Profile link (optional)<input type="url" maxLength={2000} value={link} onChange={e=>setLink(e.target.value)}/></label><button>Add contact</button>
   </form>
   <label>Target role (optional)<input maxLength={200} value={role} onChange={e=>setRole(e.target.value)}/></label>
   {contacts.map((c,i)=><article className="career-item" key={i}><div><strong>{c.name} · {c.company}</strong>{c.link&&<a href={c.link} target="_blank" rel="noopener noreferrer">Open profile ↗</a>}</div><div className="actions"><button onClick={()=>setDraft(outreachDraft(c,role,'intro'))}>Intro draft</button><button onClick={()=>setDraft(outreachDraft(c,role,'followup'))}>Follow-up draft</button><button onClick={()=>saveContacts(contacts.filter((_,n)=>n!==i))}>Remove</button></div></article>)}
   {draft&&<label>Review and copy draft<textarea rows={7} value={draft} onChange={e=>setDraft(e.target.value)}/></label>}
  </section>
  <section className="career-panel"><h2>External job inbox</h2><p>Keep links from any job website, including manual imports from the Job Tracker browser extension. These are unverified leads, not tracked applications.</p>
   <form className="career-form" onSubmit={e=>{e.preventDefault();try{saveLeads(importLeads(JSON.stringify([{title,url,company}]),leads));setTitle('');setUrl('');setCompany('')}catch(e){setMessage(e instanceof Error?e.message:'Invalid lead')}}}>
    <label>Job title<input required maxLength={200} value={title} onChange={e=>setTitle(e.target.value)}/></label><label>Job URL<input required type="url" maxLength={2000} value={url} onChange={e=>setUrl(e.target.value)}/></label><label>Company (optional)<input maxLength={100} value={company} onChange={e=>setCompany(e.target.value)}/></label><button>Save lead</button>
   </form>
   <details><summary>Import extension JSON</summary><label>Paste exported leads<textarea rows={4} maxLength={200000} value={raw} onChange={e=>setRaw(e.target.value)}/></label><button disabled={!raw.trim()} onClick={()=>{try{saveLeads(importLeads(raw,leads));setRaw('')}catch(e){setMessage(e instanceof Error?e.message:'Invalid import')}}}>Import leads</button></details>
   {leads.map(l=><article className="career-item" key={l.url}><div><strong>{l.title}</strong><small>{l.company||'Company not specified'}</small><a href={l.url} target="_blank" rel="noopener noreferrer">Open listing ↗</a></div><button onClick={()=>saveLeads(leads.filter(x=>x.url!==l.url))}>Remove</button></article>)}
  </section>
  <small>Contacts and external leads are kept only in this browser for this account, including after sign-out. Remove them on shared devices. Do not save sensitive URL parameters. They are not sent to Sheets or other services.</small>
  {message&&<p role="status" className="notice">{message}</p>}
 </div>
}
