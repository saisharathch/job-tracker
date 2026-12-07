import React,{useMemo,useState} from 'react';
import {utcToday,type ApplicationRow} from './application-planner';
import {addPreset,readPreferences,writePreferences,weeklyActivity,normalizeGoal,exportColumns,rowsCsv,MAX_PRESETS,type SearchSettings,type SavedSearch} from './productivity';

function load(account:string){
 try{return readPreferences(window.localStorage,account)}catch{return {presets:[],weeklyGoal:null}}
}
function errorMessage(e:unknown){return e instanceof Error?e.message:'Browser storage is unavailable.'}

export function SavedSearches({account,settings,onApply}:{account:string;settings:SearchSettings;onApply:(s:SearchSettings)=>void}){
 const [presets,setPresets]=useState<SavedSearch[]>(()=>load(account).presets);
 const [name,setName]=useState(''),[selected,setSelected]=useState(''),[message,setMessage]=useState(''),[failed,setFailed]=useState(false);
 function save(){
  try{
   const current=readPreferences(window.localStorage,account).presets;
   const next=writePreferences(window.localStorage,account,{presets:addPreset(current,name,settings)});
   setPresets(next.presets);setSelected(name.trim());setName('');setMessage('Search saved.');setFailed(false);
  }catch(e){setMessage(errorMessage(e));setFailed(true)}
 }
 function remove(){
  if(!selected)return;
  try{
   const current=readPreferences(window.localStorage,account).presets;
   const next=writePreferences(window.localStorage,account,{presets:current.filter(p=>p.name!==selected)});
   setPresets(next.presets);setSelected('');setMessage('Search preset removed.');setFailed(false);
  }catch(e){setMessage(errorMessage(e));setFailed(true)}
 }
 return <details className="savedsearches">
  <summary>My saved searches ({presets.length}/{MAX_PRESETS})</summary>
  <div className="productivitycontrols">
   <label>Saved preset<select value={selected} onChange={e=>setSelected(e.target.value)}><option value="">Choose a search</option>{presets.map(p=><option key={p.name}>{p.name}</option>)}</select></label>
   <button disabled={!selected} onClick={()=>{const p=presets.find(p=>p.name===selected);if(p){onApply(p.settings);setMessage('Search applied.');setFailed(false)}}}>Apply preset</button>
   <button disabled={!selected} onClick={remove}>Delete preset</button>
  </div>
  <div className="productivitycontrols"><label>Save current filters<input maxLength={60} placeholder="e.g. Remote software roles" value={name} onChange={e=>setName(e.target.value)}/></label><button disabled={!name.trim()||presets.length>=MAX_PRESETS} onClick={save}>Save search</button></div>
  <small>Preferences are kept in this browser for this signed-in account, not synced between devices. They do not store results. Avoid sensitive text on shared devices.</small>
  {message&&<p className={failed?'error':'notice'} role={failed?'alert':'status'}>{message}</p>}
 </details>
}

export function ProductivityPanel({account,rows,ready}:{account:string;rows:ApplicationRow[];ready:boolean}){
 const [goal,setGoal]=useState<number|null>(()=>load(account).weeklyGoal);
 const [draft,setDraft]=useState(goal===null?'':String(goal)),[message,setMessage]=useState(''),[failed,setFailed]=useState(false);
 const today=utcToday();
 const activity=useMemo(()=>weeklyActivity(rows,today),[rows,today]);
 const max=Math.max(1,...activity.days.map(d=>d.count));
 function save(){
  const value=draft.trim()===''?null:normalizeGoal(Number(draft));
  if(draft.trim()!==''&&value===null){setMessage('Enter a whole number from 1 to 500, or leave blank to clear.');setFailed(true);return}
  try{
   const next=writePreferences(window.localStorage,account,{weeklyGoal:value});
   setGoal(next.weeklyGoal);setDraft(next.weeklyGoal===null?'':String(next.weeklyGoal));setMessage(value===null?'Weekly goal cleared.':'Weekly goal saved.');setFailed(false);
  }catch(e){setMessage(errorMessage(e));setFailed(true)}
 }
 return <section className="plannerpanel productivity" aria-label="Application productivity">
  <h2>Weekly application goal</h2><small>Monday–Sunday (UTC) · {activity.start} to {activity.end} · based on recorded application dates, not status-change dates.</small>
  <div className="productivitycontrols"><label>Applications per week<input type="number" min={1} max={500} step={1} placeholder="Set a goal" value={draft} onChange={e=>setDraft(e.target.value)}/></label><button onClick={save}>Save goal</button></div>
  <small>Leave blank and save to clear. Goal is stored only in this browser for your signed-in account.</small>
  {message&&<p className={failed?'error':'notice'} role={failed?'alert':'status'}>{message}</p>}
  {ready?<><div className="plannerstats"><div><small>This week</small><strong>{activity.completed}{goal!==null?' / '+goal:''}</strong></div><div><small>Previous week (complete)</small><strong>{activity.previous}</strong></div>{goal!==null&&<div><small>{activity.completed>=goal?'Goal reached':'Remaining'}</small><strong>{Math.max(0,goal-activity.completed)}</strong></div>}</div>
   {goal!==null&&<progress aria-label="Weekly application goal progress" value={Math.min(goal,activity.completed)} max={goal}/>}
   <h3>Applications this week</h3><div className="activitydays">{activity.days.map((d,i)=><div key={d.date}><small>{['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][i]}</small><div className="activitytrack" aria-hidden="true"><div style={{height:(d.count/max*100)+'%'}}/></div><strong>{d.future?'—':d.count}</strong><small>{d.date.slice(5)}</small></div>)}</div>
   <small>{activity.missing} tracked applications have missing, invalid or future dates and are excluded. Completed and rejected applications still count toward their recorded application week.</small></>:<p role="status">Application activity is unavailable while the register loads.</p>}
 </section>
}

export function CsvExport({rows,applications,scope,disabled}:{rows:ApplicationRow[];applications:boolean;scope:string;disabled:boolean}){
 const [notes,setNotes]=useState(false),[message,setMessage]=useState(''),[failed,setFailed]=useState(false);
 function download(){
  try{
   const csv=rowsCsv(rows,exportColumns(applications,notes));
   const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'}));
   const a=document.createElement('a');a.href=url;a.download='job-tracker-'+(applications?'applications':'jobs')+'-'+utcToday()+'.csv';
   try{document.body.appendChild(a);a.click();setMessage('CSV download requested.');setFailed(false)}
   finally{a.remove();window.setTimeout(()=>URL.revokeObjectURL(url),1000)}
  }catch(e){setMessage(errorMessage(e));setFailed(true)}
 }
 return <section className="csvexport" aria-label="Data export">
  <div className="productivitycontrols"><button disabled={disabled||rows.length===0} onClick={download}>Export CSV ({disabled?'—':rows.length})</button><small>{scope}. Download stays on your device.</small>{applications&&<label className="exportnotes"><input type="checkbox" checked={notes} onChange={e=>setNotes(e.target.checked)}/> Include private notes</label>}</div>
  {message&&<small role={failed?'alert':'status'}>{message}</small>}
 </section>
}
