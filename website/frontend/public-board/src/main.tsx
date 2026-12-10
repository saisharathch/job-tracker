import React, {useEffect, useState} from "react";
import {createRoot} from "react-dom/client";
import {ArrowUpRight, Bookmark, BriefcaseBusiness, Search, MapPin} from "lucide-react";
import {parseSnapshot, freshJobs, filterJobs, EIGHT_HOURS} from "./model";
import type {Snapshot, Filters} from "./model";
import "./style.css";

const initial: Filters = {search:"",company:"",remote:false,type:"",salary:false,days:"",saved:false};
const storageKey = "job-tracker-public-saved-v1";
function readSaved(): Set<string> {
  try { const ids: unknown = JSON.parse(localStorage.getItem(storageKey) || "[]"); return new Set(Array.isArray(ids) ? ids.filter((id): id is string => typeof id === "string" && /^[a-f0-9]{32}$/.test(id)).slice(0,5000) : []); } catch { return new Set(); }
}
function App() {
  const [snapshot,setSnapshot] = useState<Snapshot|null>(null);
  const [failed,setFailed] = useState(false);
  const [now,setNow] = useState(Date.now);
  const [filters,setFilters] = useState(initial);
  const [saved,setSaved] = useState(readSaved);
  const [limit,setLimit] = useState(30);
  useEffect(() => {
    let active = true; let controller: AbortController | undefined;
    const refresh = async () => {
      controller?.abort(); const request = new AbortController(); controller = request;
      setNow(Date.now());
      try {
        const r = await fetch("/jobs.json",{cache:"no-cache",signal:request.signal});
        if (!r.ok) throw new Error("Unavailable");
        const data = parseSnapshot(await r.json());
        if (active && !request.signal.aborted) {setSnapshot(data);setFailed(false);setNow(Date.now());}
      } catch {if (active && !request.signal.aborted) setFailed(true);}
    };
    void refresh();
    const timer = window.setInterval(refresh,60000);
    window.addEventListener("focus",refresh);
    return () => {active=false;controller?.abort();clearInterval(timer);window.removeEventListener("focus",refresh);};
  },[]);
  const update = (patch: Partial<Filters>) => {setFilters(old=>({...old,...patch}));setLimit(30);};
  const toggle = (id: string) => {
    const next = new Set(saved); if (next.has(id)) next.delete(id); else next.add(id);
    setSaved(next);try {localStorage.setItem(storageKey,JSON.stringify([...next]));} catch {/* browser storage unavailable */}
  };
  const jobs = snapshot ? freshJobs(snapshot,now) : [];
  const companies = [...new Set(jobs.map(j=>j.company))].sort();
  const visible = filterJobs(jobs,filters,saved,now);
  const generated = snapshot?.generated_at ? Date.parse(snapshot.generated_at) : NaN;
  const isCurrent = Number.isFinite(generated) && generated <= now && now-generated <= EIGHT_HOURS;
  return <>
    <header><div className="nav"><div className="brand"><span className="mark"><BriefcaseBusiness size={21}/></span> Job Tracker</div>
      <button className="saved" aria-pressed={filters.saved} onClick={()=>update({saved:!filters.saved})}><Bookmark size={18}/> {filters.saved ? "All jobs" : "Saved jobs"}</button></div></header>
    <main>
      <section className="hero"><p className="eyebrow">Software careers</p><h1>Find your next opportunity.</h1>
      <p>Explore curated openings and apply directly with employers. No account needed.</p>
      <label className="search"><Search size={22}/><input aria-label="Search jobs" placeholder="Job title, company or location" value={filters.search} onChange={e=>update({search:e.target.value})}/></label></section>
      <div className="filters">
        <label><span>Company</span><select value={filters.company} onChange={e=>update({company:e.target.value})}><option value="">All companies</option>{companies.map(c=><option key={c}>{c}</option>)}</select></label>
        <label><span>Date posted</span><select value={filters.days} onChange={e=>update({days:e.target.value})}><option value="">Last 30 days</option><option value="1">Today</option><option value="7">Last 7 days</option><option value="14">Last 14 days</option></select></label>
        <label><span>Employment type</span><select value={filters.type} onChange={e=>update({type:e.target.value})}><option value="">Any type</option><option value="full-time">Full-time</option><option value="part-time">Part-time</option><option value="contract">Contract</option><option value="internship">Internship</option></select></label>
        <label className="check"><input type="checkbox" checked={filters.remote} onChange={e=>update({remote:e.target.checked})}/> Remote</label>
        <label className="check"><input type="checkbox" checked={filters.salary} onChange={e=>update({salary:e.target.checked})}/> Salary disclosed</label>
        <button className="clear" onClick={()=>{setFilters(initial);setLimit(30);}}>Clear filters</button>
      </div>
      <div className="results"><h2>{filters.saved?"Saved opportunities":"Latest opportunities"}</h2><span aria-live="polite">{visible.length} jobs</span></div>
      {!isCurrent ? <div className="empty" role="status"><strong>{!snapshot&&!failed?"Loading opportunities…":"New listings are coming soon"}</strong><p>{snapshot?.generated_at||failed?"We’ll show listings when a current update is available. Please check back shortly.":"The public job catalog is not yet available."}</p></div> : <>
        <p className="updated">Updated {new Date(generated).toLocaleString()} {failed?"· Refresh temporarily unavailable":""} · Employer posting dates shown below</p>
        {!visible.length && <div className="empty">No current jobs match your filters.</div>}
        <div className="list">{visible.slice(0,limit).map(j=><article key={j.id} className="job">
          <div className="initials" aria-hidden="true">{j.company.slice(0,2).toUpperCase()}</div>
          <div className="jobbody"><h3>{j.title}</h3><a className="company" href={j.careers_url} target="_blank" rel="noopener noreferrer">{j.company} <ArrowUpRight size={13}/></a>
          <p className="location"><MapPin size={15}/><span>{j.location}</span></p><div className="tags">{j.remote&&<span>Remote</span>}{j.employment_type&&<span>{j.employment_type}</span>}{j.salary&&<span>{j.salary}</span>}</div><p className="date">Posted {j.posted_date}</p></div>
          <div className="actions"><button className="save" aria-label={(saved.has(j.id)?"Remove saved ":"Save ")+j.title} aria-pressed={saved.has(j.id)} onClick={()=>toggle(j.id)}><Bookmark size={19} fill={saved.has(j.id)?"currentColor":"none"}/></button><a className="apply" href={j.job_url} target="_blank" rel="noopener noreferrer">View job <ArrowUpRight size={16}/></a></div>
        </article>)}</div>
        {visible.length>limit&&<button className="more" onClick={()=>setLimit(n=>n+30)}>Show more jobs</button>}
      </>}
    </main><footer>Curated software roles · Apply on official employer sites · Saved jobs stay in this browser.</footer>
  </>;
}
createRoot(document.getElementById("root")!).render(<App/>);
