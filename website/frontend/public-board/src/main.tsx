import React, {useEffect, useMemo, useState} from "react";
import {createRoot} from "react-dom/client";
import {ArrowUpRight, Bookmark, BriefcaseBusiness, Search, MapPin} from "lucide-react";
import {parseSnapshot, freshJobs, filterJobs, EIGHT_HOURS, compactLocation, preferenceTerms, matchingTerms, orderJobs} from "./model";
import type {Snapshot, Filters} from "./model";
import {searchEmployers} from "./directory";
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
  const [view,setView] = useState<"jobs"|"companies">("jobs");
  const [companySearch,setCompanySearch] = useState("");
  const [preference,setPreference] = useState("");
  const [sort,setSort] = useState<"latest"|"relevant">("latest");
  const terms = useMemo(()=>preferenceTerms(preference),[preference]);
  useEffect(() => {
    let active = true; let controller: AbortController | undefined;
    const refresh = async () => {
      controller?.abort(); const request = new AbortController(); controller = request;
      setNow(Date.now());
      const timeout=window.setTimeout(()=>request.abort(),12000);
      try {
        const r = await fetch("/jobs.json",{cache:"no-cache",signal:request.signal});
        if (!r.ok) throw new Error("Unavailable");
        const data = parseSnapshot(await r.json());
        if (active && !request.signal.aborted) {setSnapshot(data);setFailed(false);setNow(Date.now());}
      } catch {if (active && controller===request) setFailed(true);}
      finally {window.clearTimeout(timeout); }
    };
    void refresh();
    const timer = window.setInterval(()=>{setNow(Date.now()); if(document.visibilityState==="visible") void refresh();},300000);
    window.addEventListener("focus",refresh);
    return () => {active=false;controller?.abort();clearInterval(timer);window.removeEventListener("focus",refresh);};
  },[]);
  const update = (patch: Partial<Filters>) => {setFilters(old=>({...old,...patch}));setLimit(30);};
  const toggle = (id: string) => {
    const next = new Set(saved); if (next.has(id)) next.delete(id); else next.add(id);
    setSaved(next);try {localStorage.setItem(storageKey,JSON.stringify([...next]));} catch {/* browser storage unavailable */}
  };
  const jobs = useMemo(()=>snapshot ? freshJobs(snapshot,now) : [],[snapshot,now]);
  const companies = useMemo(()=>[...new Set(jobs.map(j=>j.company))].sort(),[jobs]);
  const visible = useMemo(()=>orderJobs(filterJobs(jobs,filters,saved,now),sort,terms),[jobs,filters,saved,now,sort,terms]);
  const generated = snapshot?.generated_at ? Date.parse(snapshot.generated_at) : NaN;
  const isCurrent = Number.isFinite(generated) && generated <= now && now-generated <= EIGHT_HOURS;
  return <>
    <a className="skip" href="#main">Skip to content</a><header><div className="nav"><div className="brand"><span className="mark"><BriefcaseBusiness size={21}/></span> Job Tracker</div>
      <button className="saved" aria-pressed={filters.saved} onClick={()=>{setView("jobs");update({saved:!filters.saved});}}><Bookmark size={18}/> {filters.saved ? "All jobs" : "Saved jobs"}</button></div></header>
    <main id="main">
      <section className="hero"><p className="eyebrow">Software careers</p><h1>Find your next opportunity.</h1>
      <p>Find software roles and explore official employer career pages. No account needed.</p>
      <div className="tabs" aria-label="Browse"><button aria-pressed={view==="jobs"} onClick={()=>setView("jobs")}>Job listings</button><button aria-pressed={view==="companies"} onClick={()=>setView("companies")}>Company careers</button></div>
      {view==="jobs"&&<label className="search"><Search size={22}/><input aria-label="Search jobs" placeholder="Job title, company or location" value={filters.search} onChange={e=>update({search:e.target.value})}/></label>}</section>
      {view==="companies" ? <section aria-labelledby="directory-title"><h2 id="directory-title">Official company career pages</h2><p>Visit employers directly for current openings. This directory does not claim that every employer is hiring.</p><label className="search"><Search size={20}/><input aria-label="Find a company" placeholder="Find a company" value={companySearch} onChange={e=>setCompanySearch(e.target.value)}/></label><div className="directory">{searchEmployers(companySearch).map(e=><a key={e.name} href={e.url} target="_blank" rel="noopener noreferrer"><span>{e.name}</span><ArrowUpRight size={17}/></a>)}</div>{!searchEmployers(companySearch).length&&<p role="status">No companies found.</p>}</section> : <>
      {isCurrent && jobs.length>0 && <><details className="preferences"><summary>Personalize job order (optional)</summary><label>Job title keywords<input value={preference} maxLength={160} placeholder="e.g. frontend, backend, React" onChange={e=>{setPreference(e.target.value);setSort("relevant");setLimit(30);}}/></label><p>Uses title keywords only, not resume qualifications. Your input stays in this page.</p><label>Sort by<select value={sort} onChange={e=>{setSort(e.target.value==="relevant"?"relevant":"latest");setLimit(30);}}><option value="latest">Newest first</option><option value="relevant">Title keyword relevance</option></select></label></details>
      <div className="filters">
        <label><span>Company</span><select value={filters.company} onChange={e=>update({company:e.target.value})}><option value="">All companies</option>{companies.map(c=><option key={c}>{c}</option>)}</select></label>
        <label><span>Date posted</span><select value={filters.days} onChange={e=>update({days:e.target.value})}><option value="">Last 30 days</option><option value="1">Today</option><option value="7">Last 7 days</option><option value="14">Last 14 days</option></select></label>
        <label><span>Employment type</span><select value={filters.type} onChange={e=>update({type:e.target.value})}><option value="">Any type</option><option value="full-time">Full-time</option><option value="part-time">Part-time</option><option value="contract">Contract</option><option value="internship">Internship</option></select></label>
        <label className="check"><input type="checkbox" checked={filters.remote} onChange={e=>update({remote:e.target.checked})}/> Remote</label>
        <label className="check"><input type="checkbox" checked={filters.salary} onChange={e=>update({salary:e.target.checked})}/> Salary disclosed</label>
        <button className="clear" onClick={()=>{setFilters(initial);setLimit(30);}}>Clear filters</button>
      </div></>}
      <div className="results"><h2>{filters.saved?"Saved opportunities":"Latest opportunities"}</h2><span aria-live="polite">{isCurrent ? `${visible.length} jobs` : ""}</span></div>
      {!isCurrent ? <div className="empty" role="status"><strong>{!snapshot&&!failed?"Loading opportunities…":"Explore employers directly"}</strong><p>{snapshot?.generated_at||failed?"A current listing update is unavailable. Visit the official company pages in the meantime.":"Individual job listings are not published yet. Browse the official company career pages for openings."}</p><button className="more" onClick={()=>setView("companies")}>Browse company careers</button></div> : <>
        <p className="updated">Updated {new Date(generated).toLocaleString()} {failed?"· Refresh temporarily unavailable":""} · Employer posting dates shown below</p>
        {!visible.length && <div className="empty">No current jobs match your filters.</div>}
        <div className="list">{visible.slice(0,limit).map(j=><article key={j.id} className="job">
          <div className="initials" aria-hidden="true">{j.company.slice(0,2).toUpperCase()}</div>
          <div className="jobbody"><h3>{j.title}</h3><a className="company" href={j.careers_url} target="_blank" rel="noopener noreferrer">{j.company} <ArrowUpRight size={13}/></a>
          <p className="location"><MapPin size={15}/><span>{compactLocation(j.location,j.remote)}</span></p>{compactLocation(j.location,j.remote)!==j.location&&<details className="location-detail"><summary>All locations</summary><p>{j.location}</p></details>}<div className="tags">{sort==="relevant"&&matchingTerms(j,terms).length>0&&<span>Title matches: {matchingTerms(j,terms).join(", ")}</span>}{j.remote&&<span>Remote</span>}{j.employment_type&&<span>{j.employment_type}</span>}{j.salary&&<span>{j.salary}</span>}</div><p className="date">Posted {j.posted_date}</p></div>
          <div className="actions"><button className="save" aria-label={(saved.has(j.id)?"Remove saved ":"Save ")+j.title} aria-pressed={saved.has(j.id)} onClick={()=>toggle(j.id)}><Bookmark size={19} fill={saved.has(j.id)?"currentColor":"none"}/></button><a className="apply" href={j.job_url} target="_blank" rel="noopener noreferrer">View job <ArrowUpRight size={16}/></a></div>
        </article>)}</div>
        {visible.length>limit&&<button className="more" onClick={()=>setLimit(n=>n+30)}>Show more jobs</button>}
      </>}
    </>}
    </main><footer>Curated software roles · Apply on official employer sites · Saved jobs stay in this browser.</footer>
  </>;
}
createRoot(document.getElementById("root")!).render(<App/>);
