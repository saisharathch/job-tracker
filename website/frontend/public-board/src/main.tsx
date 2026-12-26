import React, {useEffect, useMemo, useRef, useState} from "react";
import {createRoot} from "react-dom/client";
import {ArrowUpRight, Bookmark, BriefcaseBusiness, Search, MapPin, SlidersHorizontal, Moon, Sun, Share2, X} from "lucide-react";
import {parseSnapshot, freshJobs, inventoryStatus, filterJobs, EIGHT_HOURS, compactLocation, preferenceTerms, matchingTerms, orderJobs,
  initialFilters, readFilters, jobIdFromHash, workplace, LEVELS, TYPES, SKILLS} from "./model";
import type {Snapshot, Filters, Job} from "./model";
import {searchEmployers, categories, companySlug, companyPage, companyBookmarks, directoryQuery} from "./directory";
import "./style.css";
import {Account} from "./Account";
import type {PublicAuthConfig} from "./auth-config";
import type {PublicIdentity} from "./auth-client";
import {useWorkspace} from "./use-workspace";
import type {Profile} from "./workspace-model";
declare const __PUBLIC_CLOUD_ENABLED__:boolean;
const Dashboard=__PUBLIC_CLOUD_ENABLED__?React.lazy(()=>import("./Dashboard")):null;
declare const __PUBLIC_AUTH_CONFIG__: PublicAuthConfig|null;

const storageKey = "job-tracker-public-saved-v1";
const recentKey = "job-tracker-public-recent-v1";
const preferencesKey = "job-tracker-public-filters-v1";
const companyKey="job-tracker-public-companies-v1";
const themeKey="job-tracker-public-theme";
function readStorage(key:string):unknown {
  try {return JSON.parse(localStorage.getItem(key)||"null");} catch {return null;}
}
function writeStorage(key:string,value:unknown) {
  try {localStorage.setItem(key,JSON.stringify(value));} catch {/* Browser storage may be unavailable. */}
}
function readIds(key:string,limit:number):string[] {
  const ids=readStorage(key);
  return Array.isArray(ids)?[...new Set(ids.filter((id):id is string=>typeof id==="string"&&/^[a-f0-9]{32}$/.test(id)))].slice(0,limit):[];
}
const workLabels={remote:"Remote",hybrid:"Hybrid",onsite:"On-site",unknown:""};
const typeLabel=(type:string)=>type?type[0].toUpperCase()+type.slice(1):"";
const posted=(day:string,now:number)=>{
  const age=Math.floor(now/86400000)-Math.floor(Date.parse(day)/86400000);
  return age===0?"Today":age===1?"Yesterday":age+" days ago";
};
function App() {
  const [identity,setIdentity]=useState<PublicIdentity|null>(null);
  const [dashboard,setDashboard]=useState(false);
  const cloudMode=__PUBLIC_CLOUD_ENABLED__&&!!identity;
  const workspace=useWorkspace(cloudMode?identity?.uid:undefined);
  const cloudBlocked=cloudMode&&(!workspace.data||workspace.busy);
  useEffect(()=>{if(!identity)setDashboard(false);},[identity]);
  const [snapshot,setSnapshot] = useState<Snapshot|null>(null);
  const [failed,setFailed] = useState(false);
  const [now,setNow] = useState(Date.now);
  const [filters,setFilters] = useState<Filters>(()=>({...initialFilters}));
  const [savedSearch,setSavedSearch]=useState<Filters|null>(()=>{const raw=readStorage(preferencesKey);return raw?readFilters(raw):null;});
  const [guestSaved,setSaved] = useState(()=>new Set(readIds(storageKey,5000)));
  const saved=useMemo(()=>cloudMode?new Set(workspace.data?.jobs||[]):guestSaved,[cloudMode,workspace.data?.jobs,guestSaved]);
  const [recent,setRecent]=useState(()=>readIds(recentKey,30));
  const [limit,setLimit] = useState(30);
  const [entry] = useState(()=>directoryQuery(location.search));
  const initialView=entry.view||(jobIdFromHash(location.hash)?"jobs":"companies");
  const [view,changeView] = useState<"jobs"|"companies"|"recent">(initialView);
  const choseView=useRef(!!entry.view||!!jobIdFromHash(location.hash));
  const setView=(next:"jobs"|"companies"|"recent")=>{choseView.current=true;setDashboard(false);changeView(next);};
  const [companySearch,setCompanySearch] = useState(entry.search);
  const [category,setCategory]=useState(entry.category);
  const [guestCompanies,setSavedCompanies]=useState(()=>companyBookmarks(readStorage(companyKey)));
  const savedCompanies=cloudMode?workspace.data?.companies||[]:guestCompanies;
  const [onlySavedCompanies,setOnlySavedCompanies]=useState(false);
  const toggleCompany=(name:string)=>{
    choseView.current=true;
    const slug=companySlug(name);
    if(cloudMode){void workspace.toggle("companies",slug);return;}
    setSavedCompanies(old=>{
      const next=old.includes(slug)?old.filter(x=>x!==slug):[...old,slug];
      writeStorage(companyKey,next);return next;
    });
  };
  const [preference,setPreference] = useState("");
  const [sort,setSort] = useState<"latest"|"relevant">("latest");
  const [advanced,setAdvanced]=useState(false);
  const [selectedId,setSelectedId]=useState(()=>jobIdFromHash(location.hash));
  const [shareValue,setShareValue]=useState("");
  const [notice,setNotice]=useState("");
  const [theme,setTheme]=useState<"light"|"dark">(()=> {
    const savedTheme=readStorage(themeKey);
    return savedTheme==="dark"||savedTheme==="light"?savedTheme:matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";
  });
  const terms = useMemo(()=>preferenceTerms(preference),[preference]);
  useEffect(()=>{document.documentElement.dataset.theme=theme;writeStorage(themeKey,theme);},[theme]);
  useEffect(()=>{
    const changed=()=>{setSelectedId(jobIdFromHash(location.hash));setShareValue("");setNotice("");};
    window.addEventListener("hashchange",changed);
    return ()=>window.removeEventListener("hashchange",changed);
  },[]);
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
        if (active && !request.signal.aborted) {setSnapshot(data);setFailed(false);setNow(Date.now());if(!choseView.current){choseView.current=true;if(data.generated_at!==null)changeView("jobs");}}
      } catch {if (active && controller===request) setFailed(true);}
      finally {window.clearTimeout(timeout); }
    };
    void refresh();
    // Age results every minute even between network refreshes, and immediately
    // after returning to the tab. Only the public same-origin JSON is fetched.
    const age = window.setInterval(()=>setNow(Date.now()),60000);
    const timer = window.setInterval(()=>{if(document.visibilityState==="visible") void refresh();},300000);
    const visibility=()=>{if(document.visibilityState==="visible")void refresh();};
    document.addEventListener("visibilitychange",visibility);
    window.addEventListener("focus",refresh);
    return () => {active=false;controller?.abort();clearInterval(timer);clearInterval(age);window.removeEventListener("focus",refresh);document.removeEventListener("visibilitychange",visibility);};
  },[]);
  const update = (patch: Partial<Filters>) => {setFilters(old=>({...old,...patch}));setLimit(30);};
  const toggle = (id: string) => {
    if(cloudMode){void workspace.toggle("jobs",id);return;}
    const next = new Set(saved); if (next.has(id)) next.delete(id); else if(next.size<5000)next.add(id);
    setSaved(next);writeStorage(storageKey,[...next]);
  };
  const markViewed=(id:string)=>{setRecent(old=>{const next=[id,...old.filter(x=>x!==id)].slice(0,30);writeStorage(recentKey,next);return next;});};
  const selectJob=(id:string)=>{location.hash="job="+id;setSelectedId(id);markViewed(id);setShareValue("");setNotice("");};
  const closeJob=()=>{
    const trigger=selectedId?document.getElementById("job-title-"+selectedId):null;
    history.replaceState(null,"",location.pathname+location.search);setSelectedId("");setShareValue("");setNotice("");
    trigger?.focus({preventScroll:true});
  };
  const share=async(id:string)=>{
    const value=location.origin+"/#job="+id;
    try {await navigator.clipboard.writeText(value);setNotice("Job link copied.");setShareValue("");}
    catch {setShareValue(value);setNotice("Copy the job link below.");}
  };
  const jobs = useMemo(()=>snapshot ? freshJobs(snapshot,now) : [],[snapshot,now]);
  const inventory=useMemo(()=>inventoryStatus(snapshot,now,failed),[snapshot,now,failed]);
  const companies = useMemo(()=>[...new Set(jobs.map(j=>j.company))].sort(),[jobs]);
  const currentById=useMemo(()=>new Map(jobs.map(j=>[j.id,j])),[jobs]);
  const selected=currentById.get(selectedId);
  useEffect(()=>{
    if(selectedId&&selected) {
      markViewed(selectedId);
      const panel=document.getElementById("job-detail");
      panel?.focus({preventScroll:true});
      panel?.scrollIntoView({block:"start"});
    }
  },[selectedId,!!selected]);
  const filtered=useMemo(()=>orderJobs(filterJobs(jobs,filters,saved,now),sort,terms),[jobs,filters,saved,now,sort,terms]);
  const visible=view==="recent"?recent.flatMap(id=>{const j=currentById.get(id);return j?[j]:[];}):filtered;
  const generated = snapshot?.generated_at ? Date.parse(snapshot.generated_at) : NaN;
  const isCurrent = Number.isFinite(generated) && generated <= now && now-generated <= EIGHT_HOURS;
  const directory=useMemo(()=>searchEmployers(companySearch,category).filter(e=>!onlySavedCompanies||savedCompanies.includes(companySlug(e.name))),[companySearch,category,onlySavedCompanies,savedCompanies]);
  const countByCompany=useMemo(()=>{const counts=new Map<string,number>();for(const j of jobs)counts.set(j.company,(counts.get(j.company)||0)+1);return counts;},[jobs]);
  const clear=()=>{setFilters({...initialFilters,saved:filters.saved});setLimit(30);setPreference("");setSort("latest");};
  const browseJobs=()=>{setView("jobs");update({saved:false});};
  const card=(j:Job)=><article key={j.id} className="job">
    <div className="initials" aria-hidden="true">{j.company.slice(0,2).toUpperCase()}</div>
    <div className="jobbody">
      <h3><button className="title-button" id={"job-title-"+j.id} onClick={()=>selectJob(j.id)}>{j.title}</button></h3>
      <a className="company" href={j.careers_url} target="_blank" rel="noopener noreferrer">{j.company} <ArrowUpRight size={13}/></a>
      <p className="location"><MapPin size={15}/><span>{compactLocation(j.location,j.remote)}</span></p>
      <div className="tags">{workLabels[workplace(j)]&&<span>{workLabels[workplace(j)]}</span>}{j.employment_type&&<span>{typeLabel(j.employment_type)}</span>}{j.salary&&<span>{j.salary}</span>}{j.sponsorship==="stated"&&<span>Sponsorship stated</span>}</div>
      {!!j.skills?.length&&<p className="skills">{j.skills.slice(0,6).join(" · ")}{j.skills.length>6?" · +"+(j.skills.length-6):""}</p>}
      {sort==="relevant"&&matchingTerms(j,terms).length>0&&<p className="skills">Title matches: {matchingTerms(j,terms).join(", ")}</p>}
      <p className="date"><time dateTime={j.posted_date} title={j.posted_date}>{posted(j.posted_date,now)}</time>{j.level?" · "+j.level:""}</p>
    </div>
    <div className="actions"><button className="icon-button" aria-label={(saved.has(j.id)?"Remove saved ":"Save ")+j.title} aria-pressed={saved.has(j.id)} disabled={cloudBlocked} onClick={()=>toggle(j.id)}><Bookmark size={19} fill={saved.has(j.id)?"currentColor":"none"}/></button>
      <a className="apply" href={j.job_url} onClick={()=>markViewed(j.id)} target="_blank" rel="noopener noreferrer">View job <ArrowUpRight size={16}/></a></div>
  </article>;
  return <>
    <a className="skip" href="#main">Skip to content</a><header><div className="nav">
      <a className="brand" href="/" aria-label="Job Tracker home"><span className="mark"><BriefcaseBusiness size={22}/></span>Job Tracker</a>
      <nav aria-label="Main navigation"><button className="nav-link" onClick={()=>{setView("companies");closeJob();}}>Companies</button>
      <button className="saved" aria-pressed={filters.saved&&view==="jobs"} onClick={()=>{setView("jobs");closeJob();setFilters({...initialFilters,saved:!(filters.saved&&view==="jobs")});setLimit(30);}}><Bookmark size={18}/> {filters.saved&&view==="jobs"?"All jobs":"Saved jobs"}</button>
      <button className="icon-button" aria-label={theme==="dark"?"Use light mode":"Use dark mode"} onClick={()=>setTheme(theme==="dark"?"light":"dark")}>{theme==="dark"?<Sun size={19}/>:<Moon size={19}/>}</button>{__PUBLIC_AUTH_CONFIG__&&<Account config={__PUBLIC_AUTH_CONFIG__} identity={identity} onIdentity={setIdentity} onDashboard={()=>setDashboard(true)}/>}</nav>
    </div></header>
    <main id="main">
      {cloudMode&&dashboard&&identity&&Dashboard?<React.Suspense fallback={<p role="status">Loading dashboard…</p>}><Dashboard key={identity.uid} identity={identity} workspace={workspace} onBack={()=>setDashboard(false)} onSaved={kind=>{setDashboard(false);if(kind==="companies"){setView("companies");setOnlySavedCompanies(true);}else{setView("jobs");setFilters({...initialFilters,saved:true});}}} onMatch={(p:Profile)=>{setView("jobs");setFilters({...initialFilters,search:p.location.slice(0,100)});setPreference([p.role,p.skills].filter(Boolean).join(" ").slice(0,160));setSort("relevant");setLimit(30);}}/></React.Suspense>:<>
      {cloudMode&&workspace.error&&<p className="workspace-error" role="status">{workspace.error} <button className="text-button" onClick={workspace.refresh}>Refresh workspace</button></p>}
      {cloudMode&&workspace.busy&&!workspace.data&&<p role="status" className="muted">Loading account bookmarks…</p>}
      <section className="hero"><h1>{view==="companies"?"Explore company careers.":"Find your next opportunity."}</h1><p>{view==="companies"?"Find official employer career pages and save companies to revisit.":"Explore software engineering jobs and apply directly with employers."}</p>
        <div className="tabs" aria-label="Browse"><button aria-pressed={view==="jobs"} onClick={()=>{browseJobs();closeJob();}}>Job listings</button><button aria-pressed={view==="companies"} onClick={()=>{setView("companies");closeJob();}}>Company careers</button><button aria-pressed={view==="recent"} onClick={()=>{setView("recent");closeJob();}}>Recently viewed</button></div>
        {view==="jobs"&&<label className="search"><Search size={22}/><input aria-label="Search jobs" placeholder="Job title, company, skill or location" maxLength={160} value={filters.search} onChange={e=>update({search:e.target.value})}/>{filters.search&&<button className="icon-button" aria-label="Clear search" onClick={()=>update({search:""})}><X size={17}/></button>}</label>}
      </section>
      {selectedId&&<section className="detail" id="job-detail" tabIndex={-1} aria-label="Job details" aria-live="polite">
        <button className="icon-button close" aria-label="Close job details" onClick={closeJob}><X size={20}/></button>
        {selected?<><h2>{selected.title}</h2><a className="company" href={selected.careers_url} target="_blank" rel="noopener noreferrer">{selected.company}<ArrowUpRight size={14}/></a>
          <p>{selected.location}</p><dl><dt>Date posted (UTC)</dt><dd>{selected.posted_date}</dd><dt>Employment type</dt><dd>{typeLabel(selected.employment_type)||"Not specified"}</dd><dt>Work arrangement</dt><dd>{workLabels[workplace(selected)]||"Not specified"}</dd><dt>Salary</dt><dd>{selected.salary||"Not specified"}</dd><dt>Visa sponsorship</dt><dd>{selected.sponsorship==="stated"?"Available (stated; confirm with employer)":selected.sponsorship==="unavailable"?"Not available (stated)":"Not specified"}</dd><dt>Seniority</dt><dd>{selected.level||"Not specified"}</dd><dt>Technologies mentioned</dt><dd>{selected.skills?.join(", ")||"Not specified"}</dd></dl>
          <p className="muted">Read the complete job description and confirm requirements on the employer site.</p>
          <div className="detail-actions"><a className="apply" href={selected.job_url} target="_blank" rel="noopener noreferrer" onClick={()=>markViewed(selected.id)}>Official listing <ArrowUpRight size={16}/></a><button className="secondary" disabled={cloudBlocked} onClick={()=>toggle(selected.id)}><Bookmark size={17}/>{saved.has(selected.id)?"Remove saved":"Save job"}</button><button className="secondary" onClick={()=>void share(selected.id)}><Share2 size={17}/> Share job</button></div>
          {shareValue&&<label className="share-label">Share link<input readOnly value={shareValue} onFocus={e=>e.currentTarget.select()}/></label>}{notice&&<p role="status">{notice}</p>}
        </>:<><h2>{!snapshot&&!failed?"Checking this opportunity…":"This opportunity is no longer available here"}</h2><p>Browse current jobs or visit official company career pages.</p></>}
      </section>}
      {view==="companies"?<section aria-labelledby="directory-title"><aside className="inventory-status" aria-label="Public listing availability" aria-live="polite">
        <div><strong>{inventory.state==="current"?`${inventory.jobs} current ${inventory.jobs===1?"listing":"listings"} across ${inventory.companies} ${inventory.companies===1?"employer":"employers"}`:inventory.state==="loading"?"Checking public listings…":inventory.state==="unpublished"?"Individual listings not yet published":inventory.state==="empty"?"No current published listings":"Current listing update unavailable"}</strong>
          <p>{inventory.state==="current"?"Published listings pass our source and freshness checks. Confirm availability on the employer’s site.":"Official career pages are still available below. Listing availability here does not indicate an employer has no vacancies."}</p></div>
        {inventory.state==="current"&&<button className="secondary" onClick={()=>{browseJobs();closeJob();}}>Browse listings</button>}
      </aside><div className="results"><h2 id="directory-title">Official company career pages</h2><span aria-live="polite">{directory.length} {directory.length===1?"company":"companies"}</span></div>
        <div className="directory-tools"><label className="search"><Search size={20}/><input aria-label="Find a company" placeholder="Find a company" value={companySearch} onChange={e=>{choseView.current=true;setCompanySearch(e.target.value);}}/></label><label><span className="sr-only">Industry</span><select value={category} onChange={e=>{choseView.current=true;setCategory(e.target.value);}}><option value="">All industries</option>{categories.map(c=><option key={c}>{c}</option>)}</select></label><button className="secondary" aria-pressed={onlySavedCompanies} onClick={()=>{choseView.current=true;setOnlySavedCompanies(v=>!v);}}><Bookmark size={17}/> Saved companies ({savedCompanies.length})</button></div>
        <div className="directory">{directory.map(e=><article className="employer" key={e.name}><div className="initials" aria-hidden="true">{e.name.slice(0,2).toUpperCase()}</div><div><a className="company" href={e.url} target="_blank" rel="noopener noreferrer">{e.name}<ArrowUpRight size={15}/></a><p>{e.category}</p><a className="text-button company-page" aria-label={e.name+" company page"} href={companyPage(e.name)}>Company page</a>{!!countByCompany.get(e.name)&&<button className="text-button" onClick={()=>{setView("jobs");setFilters({...initialFilters,company:e.name});setLimit(30);}}>{countByCompany.get(e.name)} current jobs</button>}</div><button className="icon-button company-bookmark" aria-label={(savedCompanies.includes(companySlug(e.name))?"Remove saved company ":"Save company ")+e.name} aria-pressed={savedCompanies.includes(companySlug(e.name))} disabled={cloudBlocked} onClick={()=>toggleCompany(e.name)}><Bookmark size={18} fill={savedCompanies.includes(companySlug(e.name))?"currentColor":"none"}/></button></article>)}</div>
        {!directory.length&&<p role="status">No companies found.</p>}</section>:<>
      {view==="jobs"&&isCurrent&&jobs.length>0&&<>
        <div className="filters">
          <label><span>Company</span><select value={filters.company} onChange={e=>update({company:e.target.value})}><option value="">All companies</option>{filters.company&&!companies.includes(filters.company)&&<option>{filters.company}</option>}{companies.map(c=><option key={c}>{c}</option>)}</select></label>
          <label><span>Date posted (UTC)</span><select value={filters.days} onChange={e=>update({days:e.target.value})}><option value="">Last 30 days</option><option value="1">Today</option><option value="7">Last 7 days</option><option value="14">Last 14 days</option></select></label>
          <label><span>Work arrangement</span><select value={filters.workplace} onChange={e=>update({workplace:e.target.value,remote:false})}><option value="">Any arrangement</option><option value="remote">Remote</option><option value="hybrid">Hybrid</option><option value="onsite">On-site</option></select></label>
          <button className="secondary" aria-expanded={advanced} onClick={()=>setAdvanced(!advanced)}><SlidersHorizontal size={18}/> More filters</button>
          <button className="text-button" onClick={clear}>Clear</button>
        </div>
        {advanced&&<div className="advanced">
          <label><span>Employment type</span><select value={filters.type} onChange={e=>update({type:e.target.value})}><option value="">Any type</option>{TYPES.map(t=><option key={t} value={t}>{typeLabel(t)}</option>)}</select></label>
          <label><span>Seniority</span><select value={filters.level} onChange={e=>update({level:e.target.value})}><option value="">Any level</option>{LEVELS.map(l=><option key={l}>{l}</option>)}</select></label>
          <label><span>Technology</span><select value={filters.skill} onChange={e=>update({skill:e.target.value})}><option value="">Any skill</option>{[...SKILLS].sort().map(s=><option key={s}>{s}</option>)}</select></label>
          <label><span>Salary range includes at least (USD)</span><input inputMode="numeric" aria-label="Minimum salary" value={filters.minPay} maxLength={7} placeholder="e.g. 100000" onChange={e=>update({minPay:e.target.value.replace(/\D/g,"").slice(0,7)})}/></label>
          <label><span>Pay period</span><select value={filters.payPeriod} onChange={e=>update({payPeriod:e.target.value})}><option value="year">Per year</option><option value="hour">Per hour</option></select></label>
          <label className="check"><input type="checkbox" checked={filters.salary} onChange={e=>update({salary:e.target.checked})}/> Salary disclosed</label>
          <label className="check"><input type="checkbox" checked={filters.sponsored} onChange={e=>update({sponsored:e.target.checked})}/> Sponsorship stated</label>
          <label><span>Optional title keywords</span><input value={preference} maxLength={160} placeholder="e.g. frontend, backend" onChange={e=>{setPreference(e.target.value);setSort("relevant");setLimit(30);}}/></label>
          <label><span>Sort by</span><select value={sort} onChange={e=>{setSort(e.target.value==="relevant"?"relevant":"latest");setLimit(30);}}><option value="latest">Newest first</option><option value="relevant">Title keyword relevance</option></select></label>
          <div className="preference-actions"><button className="secondary" onClick={()=>{const next=readFilters(filters);setSavedSearch(next);writeStorage(preferencesKey,next);}}>Save search</button>{savedSearch&&<><button className="secondary" onClick={()=>{setFilters({...savedSearch,saved:false});setLimit(30);}}>Use saved search</button><button className="text-button" onClick={()=>{setSavedSearch(null);writeStorage(preferencesKey,null);}}>Remove saved search</button></>}</div>
        </div>}
      </>}
      <div className="results"><h2>{view==="recent"?"Recently viewed":filters.saved?"Saved opportunities":"Latest opportunities"}</h2><span aria-live="polite">{isCurrent?visible.length+(visible.length===1?" job":" jobs"):""}</span></div>
      {!isCurrent?<div className="empty" role="status"><strong>{!snapshot&&!failed?"Loading opportunities…":"Explore employers directly"}</strong><p>{snapshot?.generated_at||failed?"A current listing update is unavailable. Visit the official company pages in the meantime.":"Individual job listings are not published yet. Browse the official company career pages for openings."}</p><button className="secondary" onClick={()=>setView("companies")}>Browse company careers</button></div>:<>
        {!visible.length&&<div className="empty">{view==="recent"?"No recently viewed opportunities are still current.":filters.saved?"No saved opportunities match your current filters.":jobs.length===0?"No current published listings. Employers may have openings on their official career pages.":"No current jobs match your filters."}{view==="jobs"&&!filters.saved&&<button className="secondary" onClick={()=>setView("companies")}>Browse company careers</button>}</div>}
        {failed&&<p className="muted" role="status">Showing current listings from the last successful update.</p>}
        <div className="list">{visible.slice(0,limit).map(card)}</div>
        {visible.length>limit&&<button className="secondary more" onClick={()=>setLimit(n=>n+30)}>Show more jobs</button>}
        {view==="recent"&&recent.length>0&&<button className="text-button more" onClick={()=>{setRecent([]);writeStorage(recentKey,[]);}}>Clear browsing history</button>}
      </>}
      </>}
    </>}
    </main><footer>Apply on official employer sites. {cloudMode?"Saved jobs and companies sync to your account; searches and browsing history stay in this browser.":"Saved jobs, companies, searches and browsing history stay in this browser."}</footer>
  </>;
}
createRoot(document.getElementById("root")!).render(<App/>);
