import {useEffect,useState} from "react";
import {BriefcaseBusiness,Bookmark,Building2,RefreshCw,Plus,ArrowLeft} from "lucide-react";
import {blankApplication,blankProfile,MAX_ITEMS,STATUSES} from "./workspace-model";
import type {Application,Profile,Status} from "./workspace-model";
import type {WorkspaceState} from "./use-workspace";
import type {PublicIdentity} from "./auth-client";
export default function Dashboard({identity,workspace,onBack,onSaved,onMatch}:{identity:PublicIdentity;workspace:WorkspaceState;onBack:()=>void;onSaved:(kind:"jobs"|"companies")=>void;onMatch:(p:Profile)=>void}){
 const data=workspace.data;
 const [profile,setProfile]=useState<Profile>(blankProfile);
 const [draft,setDraft]=useState<Application>(blankApplication);
 const [editing,setEditing]=useState<string|null>(null);
 const [form,setForm]=useState(false);
 const [tab,setTab]=useState<"overview"|"applications">("overview");
 const [notice,setNotice]=useState("");
 useEffect(()=>{if(data)setProfile(data.profile);},[data?.profile]);
 const displayName=data?.profile.name||identity.name||identity.email?.split("@")[0]||"there";
 const save=async()=>{setNotice("");if(await workspace.saveProfile(profile))setNotice("Preferences saved.");};
 const submit=async()=>{if(await workspace.saveApplication(editing||crypto.randomUUID(),{...draft,company:draft.company.trim(),title:draft.title.trim()})){setForm(false);setEditing(null);setDraft(blankApplication);setNotice("Application saved.");}};
 const counts=(status:Status)=>data?.applications.filter(a=>a.status===status).length??0;
 return <section className="dashboard" aria-label="Personal dashboard">
  <div className="dashboard-heading"><button className="text-button" onClick={onBack}><ArrowLeft size={17}/> Browse careers</button><button className="secondary" disabled={workspace.busy} onClick={workspace.refresh}><RefreshCw size={17}/> Refresh</button></div>
  <h1>Welcome, {displayName}.</h1><p className="muted">Your career search, all in one place.</p>
  {workspace.error&&<p className="workspace-error" role="status">{workspace.error}</p>}
  {workspace.busy&&!data&&<p role="status">Loading your private workspace…</p>}
  {!data?<button className="secondary" disabled={workspace.busy} onClick={workspace.refresh}>Retry workspace</button>:<>
   <div className="dashboard-stats"><button onClick={()=>onSaved("companies")}><Building2 size={22}/><strong>{data.companies.length}</strong><span>Saved companies</span></button><button onClick={()=>onSaved("jobs")}><Bookmark size={22}/><strong>{data.jobs.length}</strong><span>Saved jobs</span></button><button onClick={()=>setTab("applications")}><BriefcaseBusiness size={22}/><strong>{data.applications.length}</strong><span>Applications</span></button></div>
   <div className="tabs"><button aria-pressed={tab==="overview"} onClick={()=>setTab("overview")}>Overview</button><button aria-pressed={tab==="applications"} onClick={()=>setTab("applications")}>Applications</button></div>
   {notice&&<p role="status">{notice}</p>}
   {tab==="overview"?<div className="workspace-panel"><h2>Career preferences</h2><p className="muted">Used to help you search current, approved listings.</p>
    <form onSubmit={e=>{e.preventDefault();void save();}}><div className="workspace-fields">
     {([["name","Display name",80],["role","Target role",100],["location","Preferred location",100],["skills","Skills or keywords",200]] as const).map(([key,label,max])=><label key={key}>{label}<input maxLength={max} value={profile[key]} onChange={e=>setProfile(p=>({...p,[key]:e.target.value}))}/></label>)}
    </div><div className="workspace-actions"><button className="secondary" disabled={workspace.busy}>Save preferences</button><button type="button" className="secondary" onClick={()=>onMatch(profile)}>Find matching jobs</button></div></form>
    <p className="muted">Saved accounts are separate from guest bookmarks. Refresh to read changes from another device.</p></div>:<>
    <div className="workspace-panel"><div className="dashboard-heading"><h2>Application tracker</h2><button className="secondary" disabled={workspace.busy||data.applications.length>=MAX_ITEMS} onClick={()=>{setEditing(null);setDraft(blankApplication);setForm(true);}}><Plus size={17}/> Add application</button></div>
    <div className="pipeline">{STATUSES.map(s=><span key={s}>{s} <strong>{counts(s)}</strong></span>)}</div>
    {form&&<form className="application-form" onSubmit={e=>{e.preventDefault();void submit();}}><div className="workspace-fields">
     <label>Company<input required maxLength={100} value={draft.company} onChange={e=>setDraft(d=>({...d,company:e.target.value}))}/></label>
     <label>Job title<input required maxLength={160} value={draft.title} onChange={e=>setDraft(d=>({...d,title:e.target.value}))}/></label>
     <label>Status<select value={draft.status} onChange={e=>setDraft(d=>({...d,status:e.target.value as Status}))}>{STATUSES.map(s=><option key={s}>{s}</option>)}</select></label>
     <label>Application date<input type="date" value={draft.date} onChange={e=>setDraft(d=>({...d,date:e.target.value}))}/></label>
     <label className="workspace-wide">Notes<textarea rows={3} maxLength={1000} value={draft.notes} onChange={e=>setDraft(d=>({...d,notes:e.target.value}))}/></label>
    </div><div className="workspace-actions"><button className="secondary" disabled={workspace.busy}>Save application</button><button type="button" className="text-button" onClick={()=>setForm(false)}>Cancel</button></div></form>}
    {!data.applications.length&&<p className="muted">No applications yet. Add a role you've saved or applied to.</p>}
    {data.applications.map(a=><article className="application-row" key={a.id}><div><strong>{a.title}</strong><p>{a.company} {a.date&&"· "+a.date}</p>{a.notes&&<p>{a.notes}</p>}</div><span className="application-status">{a.status}</span><button className="text-button" onClick={()=>{const {id,...value}=a;setEditing(id);setDraft(value);setForm(true);}}>Edit</button><button className="text-button" disabled={workspace.busy} onClick={()=>{if(confirm("Delete this application?"))void workspace.deleteApplication(a.id);}}>Delete</button></article>)}
    </div></>}
  </>}
 </section>;
}
