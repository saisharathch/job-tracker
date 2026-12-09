import React,{useEffect,useMemo,useRef,useState} from 'react';
import {createRoot} from 'react-dom/client';
import {restoreSession,isJson} from './startup';
import './style.css';
import ApplicationPlanner from './ApplicationPlanner';
import {SavedSearches,ProductivityPanel,CsvExport} from './Productivity';
import type {SearchSettings} from './productivity';
import {addDays,utcToday,type ActionFilter} from './application-planner';
import {PageRequests} from './page-cache';
import {browseJobsPath,defaultAdvancedFilters,activeAdvancedCount,validResumeMatch,type AdvancedFilters} from './job-search';

type Row=Record<string,string>;
type Data={columns:string[],rows:Row[],updated_at:string,source?:string,total?:number,record_count?:number,facets?:{companies:string[],locations:string[],statuses:string[],roles?:string[],skills?:string[],sponsorships?:string[]}};
type GIS={initialize:(c:{client_id:string,callback:(r:{credential:string})=>void})=>void,renderButton:(el:HTMLElement,opts:object)=>void,disableAutoSelect:()=>void};
declare global {interface Window {google?:{accounts:{id:GIS}}}}
const views=[['matches','Top matches'],['jobs','Browse jobs'],['saved','Saved jobs'],['digest','Daily digest'],['applications','Applications'],['planner','Application planner'],['board','Application board'],['insights','Job insights'],['analytics','Analytics'],['followups','Follow-ups'],['audit','Discovery audit'],['unknown','Unknown dates']];
const fields=['application_date','interview_stage','next_interview_date','follow_up_date','application_notes'];
const stages=['','Not scheduled','Recruiter screen','Hiring manager','Technical interview','Coding assessment','System design','Final interview','Decision pending','Completed'];
function safeUrl(s:string){try{const u=new URL(s);return u.protocol==='https:'||u.protocol==='http:'?u.href:''}catch{return ''}}

// Public brand favicons, not job-board or tracking URLs. Unknown brands use initials.
const brandDomains:Record<string,string>={
 chewy:'chewy.com',walmart:'walmart.com',target:'target.com',costco:'costco.com',
 'best buy':'bestbuy.com',wayfair:'wayfair.com',etsy:'etsy.com',ebay:'ebay.com',
 shopify:'shopify.com',doordash:'doordash.com',instacart:'instacart.com',
 'home depot':'homedepot.com','the home depot':'homedepot.com',"lowe's":'lowes.com',
 lowes:'lowes.com',kroger:'kroger.com',nike:'nike.com',adidas:'adidas.com',
 nordstrom:'nordstrom.com',gap:'gap.com', 'gap inc.':'gapinc.com',
 'ulta beauty':'ulta.com',sephora:'sephora.com',staples:'staples.com',
 atlassian:'atlassian.com',salesforce:'salesforce.com',servicenow:'servicenow.com',
 workday:'workday.com',adobe:'adobe.com',intuit:'intuit.com',stripe:'stripe.com',
 paypal:'paypal.com',block:'block.xyz',square:'squareup.com',toast:'toasttab.com',
 datadog:'datadoghq.com',snowflake:'snowflake.com',mongodb:'mongodb.com',
 cloudflare:'cloudflare.com',hubspot:'hubspot.com',twilio:'twilio.com',
 'palo alto networks':'paloaltonetworks.com',splunk:'splunk.com',elastic:'elastic.co',
 zoom:'zoom.com',dropbox:'dropbox.com',box:'box.com',reddit:'reddit.com',
 pinterest:'pinterest.com',spotify:'spotify.com',uber:'uber.com',lyft:'lyft.com',
 airbnb:'airbnb.com',expedia:'expedia.com','expedia group':'expediagroup.com',
 zillow:'zillow.com',redfin:'redfin.com',carvana:'carvana.com',carmax:'carmax.com',
 'capital one':'capitalone.com',discover:'discover.com',visa:'visa.com',
 mastercard:'mastercard.com',amex:'americanexpress.com','american express':'americanexpress.com',
 fidelity:'fidelity.com','fidelity investments':'fidelity.com',robinhood:'robinhood.com',
 coinbase:'coinbase.com',affirm:'affirm.com',chime:'chime.com',sofi:'sofi.com',
 'dick\'s sporting goods':'dickssportinggoods.com', 'dell':'dell.com',
 cisco:'cisco.com',intel:'intel.com',nvidia:'nvidia.com',amd:'amd.com',
 'ticketmaster':'ticketmaster.com','live nation':'livenation.com'
};
const failedBrandImages=new Set<string>();
function CompanyMark({company}:{company:string}){
 const name=company.trim().toLowerCase();
 const domain=Object.prototype.hasOwnProperty.call(brandDomains,name)?brandDomains[name]:undefined;
 const [failed,setFailed]=useState(false);
 const initials=(company.trim()||'JT').slice(0,2).toUpperCase();
 return <span className="companymark" aria-hidden="true" style={{position:'relative',overflow:'hidden'}}>
  {initials}
  {domain&&!failed&&!failedBrandImages.has(domain)&&<img src={'https://www.google.com/s2/favicons?domain='+encodeURIComponent(domain)+'&sz=64'} alt="" loading="lazy" decoding="async" referrerPolicy="no-referrer" width={30} height={30} style={{position:'absolute',inset:0,margin:'auto',objectFit:'contain',background:'#fff',borderRadius:5}} onError={()=>{failedBrandImages.add(domain);setFailed(true)}}/>}
 </span>
}

function App(){
 const [layout,setLayout]=useState('list'),[collapsed,setCollapsed]=useState(false),[dragged,setDragged]=useState<Row|null>(null),[token,setToken]=useState(''),[restoring,setRestoring]=useState(true),[revision,setRevision]=useState(0),[detail,setDetail]=useState<Row|null>(null),[location,setLocation]=useState(''),[sort,setSort]=useState('default'),[notice,setNotice]=useState(''),[view,setView]=useState('matches'),[data,setData]=useState<Data|null>(null),[error,setError]=useState(''),[loading,setLoading]=useState(false),[query,setQuery]=useState(''),[company,setCompany]=useState(''),[status,setStatus]=useState(''),[page,setPage]=useState(0),[edit,setEdit]=useState<Row|null>(null),[saving,setSaving]=useState(false),[dark,setDark]=useState(()=>localStorage.getItem('jt-theme')==='dark');
 const [plannerMode,setPlannerMode]=useState<ActionFilter>('attention'),[plannerLimit,setPlannerLimit]=useState(20);
 const [loadedKey,setLoadedKey]=useState('');
 const [advanced,setAdvanced]=useState<AdvancedFilters>(defaultAdvancedFilters);
 const [lastBrowseFacets,setLastBrowseFacets]=useState<Data['facets']>(undefined);
 const [snapshot,setSnapshot]=useState<string|null>(null);
 useEffect(()=>{
   setSnapshot(null);
   if(!token)return;
   let stopped=false, busy=false;
   const controller=new AbortController();
   const refresh=async()=>{
     if(stopped||busy||document.hidden)return;
     busy=true;
     try{
       const r=await fetch('/api/sync-status',{cache:'no-store',credentials:'same-origin',signal:controller.signal});
       const x=r.ok?await r.json():null;
       if(!stopped)setSnapshot(typeof x?.last_snapshot_at==='string'?x.last_snapshot_at:null);
     }catch{if(!stopped)setSnapshot(null)}finally{busy=false}
   };
   void refresh();
   const timer=window.setInterval(refresh,300000);
   window.addEventListener('focus',refresh);
   return()=>{stopped=true;controller.abort();window.clearInterval(timer);window.removeEventListener('focus',refresh)};
 },[token]);
 const login=useRef<HTMLDivElement>(null);
 const editBase=useRef<Row|null>(null);
 function openEdit(row:Row){editBase.current={...row};setEdit({...row});setError('')}
 const pagesCache=useRef(new PageRequests<Data>());
 const forceReload=useRef(false);
 const observedSnapshot=useRef<string|null>(null);
 const [debouncedQuery,setDebouncedQuery]=useState('');
 useEffect(()=>{if(query===debouncedQuery)return;const timer=window.setTimeout(()=>{setDebouncedQuery(query);if(view==='jobs')setPage(0)},250);return()=>window.clearTimeout(timer)},[query,debouncedQuery,view]);
 const pathFor=(v:string)=>v==='jobs'?browseJobsPath(page,debouncedQuery,company,location,status,sort,advanced):v==='saved'?'/api/jobs?saved=true':'/api/views/'+(['board','planner'].includes(v)?'applications':v);
 const cacheable=(v:string)=>!['saved','applications','board','planner'].includes(v);
 function clearPages(){pagesCache.current.clear();setLastBrowseFacets(undefined)}
 function cachedPage(v:string){return cacheable(v)?pagesCache.current.fresh(pathFor(v))?.data||null:null}
 useEffect(()=>{
  if(!token){observedSnapshot.current=null;return}
  if(!snapshot||saving||edit||dragged)return;
  if(observedSnapshot.current&&observedSnapshot.current!==snapshot){
   clearPages();forceReload.current=true;setRevision(v=>v+1);
  }
  observedSnapshot.current=snapshot;
 },[token,snapshot,saving,edit,dragged]);

 useEffect(()=>{localStorage.setItem('jt-theme',dark?'dark':'light')},[dark]);
 const [startupAttempt,setStartupAttempt]=useState(0),[startupError,setStartupError]=useState(''),[startupRevision,setStartupRevision]=useState(0);
 function retryStartup(){setError('');setStartupError('');setStartupAttempt(0);setRestoring(true);setStartupRevision(v=>v+1)}
 useEffect(()=>{
   const controller=new AbortController();
   void restoreSession({signal:controller.signal,onAttempt:setStartupAttempt}).then(result=>{
    if(controller.signal.aborted||result.kind==='cancelled')return;
    if(result.kind==='ready')setToken(result.email);
    else if(result.kind==='forbidden')setError('This account is not authorized. Sign in with an authorized Google account.');
    else if(result.kind==='unavailable')setStartupError('The server is still starting or temporarily unavailable. Try again to reconnect securely.');
    setRestoring(false);
   });
   return()=>controller.abort();
 },[startupRevision]);
 useEffect(()=>{if(token||restoring||startupError)return;let stopped=false;let timer:number|undefined;fetch('/api/config',{cache:'no-store',headers:{Accept:'application/json'},redirect:'error'}).then(r=>{if(!r.ok||!isJson(r.headers.get('content-type')))throw Error('Backend unavailable');return r.json()}).then(c=>{if(stopped)return;if(!c.google_client_id){setError('Google sign-in is not configured. Contact the site administrator.');return}let tries=0;const start=()=>{if(stopped)return;const g=window.google?.accounts.id;if(!g||!login.current){if(++tries<80)timer=window.setTimeout(start,250);else setError('Google sign-in could not load. Reload the page.');return}g.initialize({client_id:c.google_client_id,callback:async r=>{setError('');try{const x=await api('/api/session',{method:'POST',body:JSON.stringify({credential:r.credential})});setToken(x.email)}catch(e){setError(e instanceof Error?e.message:'Sign-in failed')}}});login.current.replaceChildren();g.renderButton(login.current,{theme:'outline',size:'large',text:'signin_with'});};start()}).catch(()=>setError('Cannot connect to the website API.'));return()=>{stopped=true;window.clearTimeout(timer)}},[token,restoring,startupError]);
 async function api(path:string,init:RequestInit={},signal?:AbortSignal){
  const epoch=pagesCache.current.epoch;
  const r=await fetch(path,{...init,signal,credentials:'same-origin',cache:'no-store',headers:{...init.headers,'Content-Type':'application/json'}});
  if((r.status===401||(r.status===403&&(!init.method||init.method==='GET')))&&!signal?.aborted&&epoch===pagesCache.current.epoch){
   clearPages();setToken('');setData(null);setEdit(null);setDetail(null);throw Error('Please sign in again.');
  }
  if(!r.ok){const x=await r.json().catch(()=>({}));throw Error(typeof x.detail==='string'?x.detail:'Request failed')}
  return r.json();
 }
 useEffect(()=>{
  if(!token)return;
  let active=true;
  const key=pathFor(view),cache=pagesCache.current,epoch=cache.epoch;
  const force=forceReload.current;forceReload.current=false;
  const allowed=cacheable(view);
  const previous=allowed?cache.peek(key)?.data||null:null;
  const fresh=allowed&&!force?cache.fresh(key):undefined;
  setError('');
  if(fresh){setData(fresh.data);setLoadedKey(key);setLoading(false);return}
  setLoading(true);setLoadedKey('');setData(previous);
  // Only explicit reload bypasses both cache layers; regular navigation shares
  // pending GETs, allowing fast back-and-forth without duplicate requests.
  const url=force?key+(key.includes('?')?'&':'?')+'refresh=true':key;
  cache.request(key,signal=>api(url,{},signal),allowed,force).then(d=>{
   if(active&&epoch===cache.epoch){setData(d);setLoadedKey(key);setDetail(old=>old?.job_key?(d.rows.find(r=>r.job_key===old.job_key&&r.company===old.company)||null):old)}
  }).catch(e=>{if(active&&epoch===cache.epoch)setError(e instanceof Error?e.message:'Request failed')})
  .finally(()=>{if(active&&epoch===cache.epoch)setLoading(false)});
  return()=>{active=false};
 },[token,view,revision,view==='jobs'?pathFor(view):'']);
 // Refresh only while visible; do not interrupt edits or in-flight requests.
 useEffect(()=>{
  if(!token||saving||edit||loading||dragged)return;
  const refresh=()=>{
   if(document.visibilityState==='visible'&&(!cacheable(view)||!pagesCache.current.fresh(pathFor(view))))setRevision(v=>v+1);
  };
  const timer=window.setInterval(refresh,60000);
  document.addEventListener('visibilitychange',refresh);
  window.addEventListener('focus',refresh);
  window.addEventListener('online',refresh);
  return()=>{window.clearInterval(timer);document.removeEventListener('visibilitychange',refresh);window.removeEventListener('focus',refresh);window.removeEventListener('online',refresh)};
 },[token,view,saving,edit,loading,dragged,view==='jobs'?pathFor(view):'']);
 useEffect(()=>{if(view==='jobs'&&data?.facets)setLastBrowseFacets(data.facets)},[view,data]);
 const facets=view==='jobs'?(data?.facets||lastBrowseFacets):data?.facets;
 const rows=useMemo(()=>data?.rows||[],[data]);
 const searchIndex=useMemo(()=>rows.map(row=>({row,text:Object.values(row).join(' ').toLowerCase()})),[rows]);
 const companies=useMemo(()=>facets?.companies||Array.from(new Set(rows.map(r=>r.company).filter(Boolean))).sort(),[facets,rows]);
 const statusOf=(r:Row)=>r.tracking_status||r.verification_status||r.collection_status||r.status||'';
 const statuses=useMemo(()=>facets?.statuses||Array.from(new Set(rows.map(statusOf).filter(Boolean))).sort(),[facets,rows]);
 const locations=useMemo(()=>facets?.locations||Array.from(new Set(rows.map(r=>r.location).filter(Boolean))).sort(),[facets,rows]);
 const tracked=['Applied','Interview','Offer','Accepted','Rejected','Withdrawn'];
 const filtered=useMemo(()=>data?.total!==undefined?rows:searchIndex.filter(({row:r,text})=>(!location||r.location===location)&&(!company||r.company===company)&&(!status||statusOf(r)===status)&&(!query||text.includes(query.toLowerCase()))).map(({row})=>row).sort((a,b)=>sort==='recent'?(b.posted_date||'').localeCompare(a.posted_date||''):sort==='score'?Number(b.match_score||b.resume_skill_match_pct||0)-Number(a.match_score||a.resume_skill_match_pct||0):sort==='company'?(a.company||'').localeCompare(b.company||''):0),[data,rows,searchIndex,location,company,status,query,sort]);
 const total=data?.total??filtered.length;
 const pages=Math.max(1,Math.ceil(total/20));
 useEffect(()=>{if(data&&!loading)setPage(p=>Math.min(p,pages-1))},[pages,data,loading]);
 function switchView(v:string){
  if(v===view||saving||edit)return;
  const nextData=v==='jobs'?pagesCache.current.fresh(browseJobsPath(0,'','','','','default'))?.data||null:cachedPage(v);
  setLoadedKey('');setData(nextData);setLoading(!nextData);setView(v);setPlannerMode('attention');setPlannerLimit(20);setQuery('');setDebouncedQuery('');setCompany('');setStatus('');setPage(0);setEdit(null);setDetail(null);setLocation('');setSort('default');setAdvanced(defaultAdvancedFilters);setNotice('');
 }
 async function save(){if(!edit)return;setSaving(true);setError('');try{const original=editBase.current;const patch=Object.fromEntries(fields.filter(f=>(edit[f]||'')!==(original?.[f]||'')).map(f=>[f,edit[f]||'']));if(!Object.keys(patch).length){setEdit(null);return}await api('/api/applications',{method:'PATCH',body:JSON.stringify({job_key:edit.job_key,fields:patch,expected_fields:Object.fromEntries(Object.keys(patch).map(f=>[f,original?.[f]||'']))})});clearPages();setData(d=>d?{...d,rows:d.rows.map(r=>r.job_key===edit.job_key?{...r,...patch}:r)}:d);setEdit(null);setRevision(v=>v+1)}catch(e){setError(e instanceof Error?e.message:'Save failed')}finally{setSaving(false)}}
 async function changeStatus(r:Row,next:string){if(saving||loading)return;setSaving(true);setError('');setNotice('');try{const result=await api('/api/jobs/status',{method:'PATCH',body:JSON.stringify({company:r.company,job_key:r.job_key,expected_status:r.tracking_status||'New',tracking_status:next})});clearPages();setDetail(null);setPage(0);setRevision(v=>v+1);setNotice(result.register_pending?'Saved to Sheets. Application register updates on the next scheduled sync.':'Status saved to Google Sheets.')}catch(e){setError(e instanceof Error?e.message:'Update failed')}finally{setSaving(false)}}
 if(restoring||startupError)return <main className="signin"><section className="panel"><div className="brand">JT / Job Tracker</div><h1>{startupError?'Reconnect to Job Tracker':'Getting your workspace ready'}</h1>{startupError?<><p role="alert">{startupError}</p><button onClick={retryStartup}>Try again</button></>:<div role="status"><p>{startupAttempt>0?'Waiting for the server to wake up…':'Connecting securely…'} The free backend may need around a minute after inactivity. </p><progress aria-label="Connecting to Job Tracker"/><small>Keep this page open. Your jobs and application data remain private.</small></div>}</section></main>;
 if(!token)return <main className="signin"><section className="panel"><div className="brand">JT / Job Tracker</div><h1>Your next opportunity starts here.</h1><p>Private access to your job search and applications.</p><div ref={login}/>{error&&<><p role="alert" className="error">{error}</p><button onClick={retryStartup}>Try again</button></>}</section></main>;
 const icons:Record<string,string>={matches:'✧',jobs:'⌕',saved:'☆',digest:'▤',applications:'▣',planner:'◷',board:'▥',insights:'◈',analytics:'▧',followups:'◷',audit:'✓',unknown:'?'};
 const canTrack=['jobs','saved'].includes(view);
 const mark=(r:Row)=><CompanyMark key={r.company||'JT'} company={r.company||''}/>;
 const score=(r:Row)=>{
  const fit=validResumeMatch(r.resume_skill_match_pct);
  return view==='jobs'||view==='saved'?
   <>{fit!==undefined?<span className="pill">{fit}% resume fit</span>:<small>Resume fit unavailable</small>}{r.match_score&&<small>Keyword score: {r.match_score}</small>}</>:
   r.match_score?<span className="pill">{r.match_score} match</span>:null;
 };
 function clearFilters(){setQuery('');setDebouncedQuery('');setCompany('');setLocation('');setStatus('');setSort('default');setAdvanced(defaultAdvancedFilters);setPage(0);setDetail(null)}
 function applySearch(s:SearchSettings){setQuery(s.query);setDebouncedQuery(s.query);setCompany(s.company);setLocation(s.location);setStatus(s.status);setSort(s.sort);setAdvanced(s.advanced);setPage(0);setDetail(null)}
 const withCurrent=(options:string[],current:string)=>Array.from(new Set([...options,...(current?[current]:[])]));
 function changeAdvanced<K extends keyof AdvancedFilters>(key:K,value:AdvancedFilters[K]){setAdvanced(old=>({...old,[key]:value}));setPage(0);setDetail(null)}
 const advancedCount=activeAdvancedCount(advanced);
 const advancedFilters=view==='jobs'&&<section className="smartsearch" aria-label="Smart job filters">
  <div className="searchpresets" aria-label="Quick filters">
   <button aria-pressed={sort==='recommended'} onClick={()=>{setSort(sort==='recommended'?'default':'recommended');setPage(0);setDetail(null)}}>Recommended</button>
   <button aria-pressed={advanced.minMatch===80} onClick={()=>{changeAdvanced('minMatch',advanced.minMatch===80?0:80);if(advanced.minMatch!==80)setSort('recommended')}}>80%+ resume fit</button>
   <button aria-pressed={advanced.maxAgeDays===7} onClick={()=>changeAdvanced('maxAgeDays',advanced.maxAgeDays===7?0:7)}>Last 7 days</button>
   <button aria-pressed={advanced.remoteOnly} onClick={()=>changeAdvanced('remoteOnly',!advanced.remoteOnly)}>Remote</button>
   <button aria-pressed={advanced.sponsorship==='Available (stated)'} onClick={()=>changeAdvanced('sponsorship',advanced.sponsorship==='Available (stated)'?'':'Available (stated)')}>Sponsorship stated</button>
  </div>
  <details className="advancedsearch">
   <summary>Advanced filters{advancedCount>0?' ('+advancedCount+' active)':''}</summary>
   <div className="advancedgrid">
    <label>Role<select value={advanced.role} onChange={e=>changeAdvanced('role',e.target.value)}><option value="">All roles</option>{withCurrent(facets?.roles||[],advanced.role).map(r=><option key={r}>{r}</option>)}</select></label>
    <label>Skill<select value={advanced.skill} onChange={e=>changeAdvanced('skill',e.target.value)}><option value="">All skills</option>{withCurrent(facets?.skills||[],advanced.skill).map(r=><option key={r}>{r}</option>)}</select></label>
    <label>Sponsorship evidence<select value={advanced.sponsorship} onChange={e=>changeAdvanced('sponsorship',e.target.value)}><option value="">Any evidence</option>{withCurrent(['Available (stated)','Not specified',...(facets?.sponsorships||[])],advanced.sponsorship).map(r=><option key={r}>{r}</option>)}</select></label>
    <label>Posted (UTC)<select value={advanced.maxAgeDays} onChange={e=>changeAdvanced('maxAgeDays',Number(e.target.value))}><option value={0}>Any eligible date</option><option value={1}>Today</option><option value={7}>Last 7 days</option><option value={14}>Last 14 days</option><option value={30}>Last 30 days</option></select></label>
    <label>Minimum resume fit<select value={advanced.minMatch} onChange={e=>changeAdvanced('minMatch',Number(e.target.value))}><option value={0}>Any / unscored</option>{[50,70,80,90,100].map(n=><option key={n} value={n}>{n}%+</option>)}</select></label>
    <label>Work arrangement<select value={advanced.remoteOnly?'remote':'any'} onChange={e=>changeAdvanced('remoteOnly',e.target.value==='remote')}><option value="any">Any arrangement</option><option value="remote">Marked remote</option></select></label>
   </div>
  </details>
  <SavedSearches key={token} account={token} settings={{query,company,location,status,sort,advanced}} onApply={applySearch}/>
  <small>All words in your search must match. Resume fit uses stored skill evidence, not hiring probability; sponsorship must be confirmed on the official listing.</small>
 </section>;
 const exportReady=!!data&&!loading&&!saving&&!error&&loadedKey===pathFor(view)&&(view!=='jobs'||query===debouncedQuery);
 const appExport=['applications','planner','board'].includes(view);
 const filters=<div className="filters"><select aria-label="Company" value={company} onChange={e=>{setCompany(e.target.value);setPage(0)}}><option value="">All companies</option>{withCurrent(companies,company).map(c=><option key={c}>{c}</option>)}</select>{view!=='planner'&&<select aria-label="Location" value={location} onChange={e=>{setLocation(e.target.value);setPage(0)}}><option value="">All locations</option>{withCurrent(locations,location).map(l=><option key={l}>{l}</option>)}</select>}<select aria-label="Status" value={status} onChange={e=>{setStatus(e.target.value);setPage(0)}}><option value="">All statuses</option>{withCurrent(statuses,status).map(t=><option key={t}>{t}</option>)}</select>{view!=='planner'&&<select aria-label="Sort" value={sort} onChange={e=>{setSort(e.target.value);setPage(0)}}><option value="default">Default order</option><option value="recent">Newest first</option><option value="score">{view==='jobs'?'Keyword score':'Match score'}</option>{view==='jobs'&&<option value="recommended">Recommended · resume fit</option>}<option value="company">Company A–Z</option></select>}<button onClick={clearFilters}>Clear filters</button></div>;
 return <div className={'app workspace'+(dark?' dark':'')+(collapsed?' collapsed':'')}><aside><div className="brand"><span className="brandmark">JT</span><span>Job Tracker<small>Private workspace</small></span></div><button className="collapse" aria-label="Toggle sidebar" onClick={()=>setCollapsed(!collapsed)}>{collapsed?'»':'«'} Menu</button><nav>{[['DISCOVER',['matches','jobs','saved','digest']],['TRACK',['applications','planner','board','followups']],['INSIGHTS',['insights','analytics','audit','unknown']]].map(([heading,keys])=><React.Fragment key={String(heading)}><small className="navgroup">{heading}</small>{views.filter(([v])=>keys.includes(v)).map(([v,l])=><button key={v} title={l} aria-current={view===v?'page':undefined} className={view===v?'selected':''} onClick={()=>switchView(v)}><span className="navicon" aria-hidden="true">{icons[v]}</span><span className="navlabel">{l}</span></button>)}</React.Fragment>)}</nav><button onClick={()=>setDark(!dark)}>{dark?'Light':'Dark'} mode</button><button onClick={async()=>{try{await api('/api/session',{method:'DELETE'});window.google?.accounts.id.disableAutoSelect();clearPages();setToken('');setData(null);setEdit(null);setDetail(null);setError('')}catch(e){setError(e instanceof Error?e.message:'Logout failed')}}}>Sign out</button></aside><main><div className="topbar"><input aria-label="Search current view" placeholder={view==='jobs'?'Search title, company, skills…':'Search jobs, companies, skills or notes…'} maxLength={500} value={query} onChange={e=>{setQuery(e.target.value);if(view!=='jobs')setPage(0)}}/><span className="avatar" title={token}>{token.slice(0,1).toUpperCase()}</span></div><header><div><small>PERSONAL CAREER WORKSPACE</small><h1>{views.find(v=>v[0]===view)?.[1]}</h1></div><button disabled={loading||saving||!!edit} onClick={()=>{forceReload.current=true;setRevision(v=>v+1)}}>↻ Reload</button></header><div className="metrics">{[['Records',data?.record_count??rows.length],['Companies',companies.length],['Matching filters',total]].map(([label,value])=><section key={label}><small>{label}</small><strong>{!data?'—':value}</strong></section>)}</div><div className="toolbar">{filters}{!['board','planner'].includes(view)&&<div className="toggle"><button aria-pressed={layout==='list'} onClick={()=>setLayout('list')}>List</button><button aria-pressed={layout==='grid'} onClick={()=>setLayout('grid')}>Grid</button></div>}</div>{advancedFilters}{(appExport||['jobs','saved'].includes(view))&&<CsvExport key={token+':'+view} rows={view==='jobs'?rows:filtered} applications={appExport} scope={view==='jobs'?'Currently loaded job page only':appExport?'All matching application records (not just reminders)':'All matching saved jobs'} disabled={!exportReady}/>}
 {view==='planner'&&<ProductivityPanel key={token} account={token} rows={rows} ready={!!data&&!loading&&!error&&loadedKey===pathFor(view)}/>}
 {loading&&data&&<small role="status">Refreshing records…</small>}{notice&&<p role="status" className="notice">{notice}</p>}{error&&<p className="error" role="alert">{error}</p>}<div className={'contentlayout'+(detail?' hasdetail':'')}><div className="results">{loading&&!data?<div aria-busy="true" aria-label="Loading tracker data">{[1,2,3,4].map(n=><div className="skeleton" key={n}/>)}</div>:view==='planner'?data?<ApplicationPlanner rows={rows} visible={filtered} onEdit={openEdit} disabled={saving||loading} mode={plannerMode} setMode={setPlannerMode} limit={plannerLimit} setLimit={setPlannerLimit}/>:<p className="empty">Application data unavailable. Reload to try again.</p>:view==='board'?<div className="board">{[...tracked,'Other'].map(stage=>{const lane=filtered.filter(r=>stage==='Other'?!tracked.includes(statusOf(r)):statusOf(r)===stage);return <section className="lane" data-stage={stage} key={stage} onDragOver={e=>{if(dragged&&stage!=='Other'&&!saving&&!loading)e.preventDefault()}} onDrop={e=>{e.preventDefault();if(dragged&&stage!=='Other'&&!loading&&!saving&&statusOf(dragged)!==stage)changeStatus(dragged,stage);setDragged(null)}}><h2>{stage} <span>{lane.length}</span></h2>{lane.map(r=><article key={r.job_key} draggable={!saving&&!loading} onDragStart={e=>{setDragged(r);e.dataTransfer.setData('text/plain',r.job_key)}} onDragEnd={()=>setDragged(null)}><div className="jobidentity">{mark(r)}<div><strong>{r.title}</strong><small>{r.company}</small></div></div><p>{[r.interview_stage,r.next_interview_date,r.follow_up_date].filter(Boolean).join(' · ')}</p><button onClick={()=>setDetail(r)}>Details</button><select aria-label="Move application" disabled={saving||loading} value={statusOf(r)} onChange={e=>changeStatus(r,e.target.value)}>{!tracked.includes(statusOf(r))&&<option>{statusOf(r)}</option>}{tracked.map(t=><option key={t}>{t}</option>)}</select><button disabled={loading||saving} onClick={()=>openEdit(r)}>Edit notes</button></article>)}</section>})}</div>:!filtered.length?<p className="empty">No records match this view.{view==='jobs'&&<> <button onClick={clearFilters}>Clear filters</button></>}</p>:<><p className="resultcount">{total} records found</p><div className={'cards '+layout}>{(data?.total!==undefined?filtered:filtered.slice(page*20,page*20+20)).map((r,i)=><article key={(r.job_key||r.company||'row')+i} className={detail===r?'activejob':''}><button className="jobidentity" onClick={()=>setDetail(r)}>{mark(r)}<span><strong>{r.title||r.company||'Record'}</strong><small>{[r.company,r.location].filter(Boolean).join(' · ')}</small></span></button><div className="jobmeta">{score(r)}<small>{[r.posted_date,statusOf(r)].filter(Boolean).join(' · ')}</small>{r.tech_stack&&<small>{r.tech_stack}</small>}</div><div className="actions">{safeUrl(r.job_url)&&<a className="applylink" href={safeUrl(r.job_url)} target="_blank" rel="noopener noreferrer">View job ↗</a>}{canTrack&&<><button disabled={saving} onClick={()=>changeStatus(r,r.tracking_status==='Interested'?'New':'Interested')}>{r.tracking_status==='Interested'?'Unsave':'Save'}</button><button disabled={saving} onClick={()=>changeStatus(r,'Applied')}>Mark applied</button></>}{view==='applications'&&<button disabled={loading||saving} onClick={()=>openEdit(r)}>Edit</button>}</div></article>)}</div></>}{!['board','planner'].includes(view)&&data&&<footer><button disabled={page===0} onClick={()=>setPage(p=>p-1)}>Previous</button><span>Page {page+1} of {pages}</span><button disabled={page+1>=pages} onClick={()=>setPage(p=>p+1)}>Next</button></footer>}</div>{detail&&<section className="detailpane" aria-label="Job details"><div className="detailhead">{mark(detail)}<div><h2>{detail.title||detail.company}</h2><small>{detail.company}</small></div><button aria-label="Close details" onClick={()=>setDetail(null)}>×</button></div>{score(detail)}<h3>Overview</h3><dl>{Object.entries(detail).filter(([k,v])=>v&&k!=='job_url').map(([k,v])=><React.Fragment key={k}><dt>{k.replaceAll('_',' ')}</dt><dd>{v}</dd></React.Fragment>)}</dl><div className="actions">{safeUrl(detail.job_url)&&<a className="applylink" href={safeUrl(detail.job_url)} target="_blank" rel="noopener noreferrer">Official listing ↗</a>}{canTrack&&<button disabled={saving} onClick={()=>changeStatus(detail,'Applied')}>Mark as Applied</button>}{['applications','board','planner'].includes(view)&&<button disabled={loading||saving} onClick={()=>openEdit(detail)}>Edit application</button>}</div></section>}</div>{data&&<small>Data retrieved {new Date(data.updated_at).toLocaleString()} (not employer posting sync time) · {data.source==='postgresql'?'PostgreSQL mirror':'Google Sheets'}</small>}{token&&<div><small>Last successful database snapshot: {snapshot?new Date(snapshot).toLocaleString():'Unavailable'}{snapshot&&Date.now()-Date.parse(snapshot)>4*3600000?' · older than 4 hours':''} (not employer posting time)</small></div>}</main>{edit&&<div className="overlay"><section className="panel" role="dialog" aria-modal="true" aria-label="Edit application"><h2>{edit.title}</h2>{fields.map(f=><label key={f}>{f.replaceAll('_',' ')}{f==='interview_stage'?<select value={edit[f]||''} onChange={e=>setEdit({...edit,[f]:e.target.value})}>{edit[f]&&!stages.includes(edit[f])&&<option>{edit[f]}</option>}{stages.map(s=><option key={s}>{s}</option>)}</select>:f==='application_notes'?<textarea maxLength={10000} value={edit[f]||''} onChange={e=>setEdit({...edit,[f]:e.target.value})}/>:<input type="date" value={edit[f]||''} onChange={e=>setEdit({...edit,[f]:e.target.value})}/>}</label>)}<div className="actions plannerquick"><button disabled={saving} onClick={()=>setEdit({...edit,follow_up_date:addDays(utcToday(),7)})}>Follow up in 7 days</button><button disabled={saving||!edit.follow_up_date} onClick={()=>setEdit({...edit,follow_up_date:''})}>Clear follow-up date</button></div><small>Date shortcuts update the draft only; save to confirm.</small>{error&&<p role="alert" className="error">{error}</p>}<div className="actions"><button disabled={saving} onClick={()=>setEdit(null)}>Cancel</button><button disabled={saving} onClick={save}>{saving?'Saving…':'Save changes'}</button></div></section></div>}</div>
}
createRoot(document.getElementById('root')!).render(<App/>);
