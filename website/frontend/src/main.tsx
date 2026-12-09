import React,{lazy,Suspense,useEffect,useMemo,useRef,useState} from 'react';
import {Search,X,RefreshCw,MoreHorizontal,List,Grid,ChevronLeft,ChevronRight,SlidersHorizontal,SearchX} from 'lucide-react';
import {createRoot} from 'react-dom/client';
import {restoreSession,isJson} from './startup';
import './style.css';
import ApplicationPlanner from './ApplicationPlanner';
import CompanyMark from './CompanyMark';
import CompanyLink from './CompanyLink';
import JobDetails from './JobDetails';
import WorkspaceNav from './WorkspaceNav';
import JobCard from './JobCard';
import DiscoveryFilters from './DiscoveryFilters';
import JobComparison from './JobComparison';
import {discoveryEligible} from './job-freshness';
import {comparisonId,compareToggle,COMPARE_LIMIT,type ComparedJob} from './job-comparison';
import {reportViews,emptyReportFilters,countReportFilters,matchesReport,queryTerms,reportOrder,reportScore,reportSkillFit,canStartTracking,type ReportFilters} from './discovery-filters';
import {discoveryViews,selectedJob,sameJob,readPreference,writePreference} from './workspace-ui';
import {parseSyncInfo,readBackend,type SyncInfo,type Backend} from './data-status';
import {SavedSearches,ProductivityPanel,CsvExport} from './Productivity';
import type {SearchSettings} from './productivity';
import {addDays,utcToday,type ActionFilter} from './application-planner';
import {PageRequests} from './page-cache';
import {RefreshState,newerSnapshot} from './refresh-state';
import SalaryRangeFilters from './SalaryRangeFilters';
import {browseJobsPath,defaultAdvancedFilters,activeAdvancedCount,type AdvancedFilters} from './job-search';

const CompanyDirectory=lazy(()=>import('./CompanyDirectory'));
const CareerDashboard=lazy(()=>import('./CareerDashboard'));
const MatchAlerts=lazy(()=>import('./MatchAlerts'));
const AnalyticsSummary=lazy(()=>import('./AnalyticsSummary'));

type Row=Record<string,string>;
type Data={columns:string[],rows:Row[],updated_at:string,source?:string,transport?:Backend,total?:number,record_count?:number,facets?:{companies:string[],locations:string[],statuses:string[],roles?:string[],skills?:string[],sponsorships?:string[],salary_periods?:{annual:number,hourly:number,unspecified:number},employment_counts?:Record<string,number>}};
type GIS={initialize:(c:{client_id:string,callback:(r:{credential:string})=>void})=>void,renderButton:(el:HTMLElement,opts:object)=>void,disableAutoSelect:()=>void};
declare global {interface Window {google?:{accounts:{id:GIS}}}}
const views=[['dashboard','Career dashboard'],['matches','Top matches'],['jobs','Browse jobs'],['companies','Company directory'],['saved','Saved jobs'],['digest','Daily digest'],['applications','Applications'],['planner','Application planner'],['board','Application board'],['insights','Job insights'],['analytics','Analytics'],['followups','Follow-ups'],['audit','Discovery audit'],['unknown','Unknown dates']];
const fields=['application_date','interview_stage','next_interview_date','follow_up_date','application_notes'];
const stages=['','Not scheduled','Recruiter screen','Hiring manager','Technical interview','Coding assessment','System design','Final interview','Decision pending','Completed'];
function safeUrl(s:string){try{const u=new URL(s);return u.protocol==='https:'||u.protocol==='http:'?u.href:''}catch{return ''}}

function App(){
 const [layout,setLayout]=useState(()=>readPreference('jt-layout','list',['list','grid'])),[collapsed,setCollapsed]=useState(()=>readPreference('jt-sidebar','expanded',['expanded','collapsed'])==='collapsed'),[dragged,setDragged]=useState<Row|null>(null),[token,setToken]=useState(''),[restoring,setRestoring]=useState(true),[revision,setRevision]=useState(0),[detail,setDetail]=useState<Row|null>(null),[location,setLocation]=useState(''),[sort,setSort]=useState('default'),[notice,setNotice]=useState(''),[view,setView]=useState('matches'),[data,setData]=useState<Data|null>(null),[error,setError]=useState(''),[loading,setLoading]=useState(false),[query,setQuery]=useState(''),[company,setCompany]=useState(''),[status,setStatus]=useState(''),[page,setPage]=useState(0),[edit,setEdit]=useState<Row|null>(null),[saving,setSaving]=useState(false),[dark,setDark]=useState(()=>localStorage.getItem('jt-theme')==='dark');
 const [wide,setWide]=useState(()=>window.matchMedia('(min-width: 1101px)').matches),[dismissedSelection,setDismissedSelection]=useState('');
 useEffect(()=>{const mq=window.matchMedia('(min-width: 1101px)');const change=()=>setWide(mq.matches);mq.addEventListener('change',change);return()=>mq.removeEventListener('change',change)},[]);
 useEffect(()=>writePreference('jt-layout',layout),[layout]);
 useEffect(()=>writePreference('jt-sidebar',collapsed?'collapsed':'expanded'),[collapsed]);
 const [filtersOpen,setFiltersOpen]=useState(false),[toolsOpen,setToolsOpen]=useState(false);
 const [plannerMode,setPlannerMode]=useState<ActionFilter>('attention'),[plannerLimit,setPlannerLimit]=useState(20);
 const [loadedKey,setLoadedKey]=useState('');
 const [advanced,setAdvanced]=useState<AdvancedFilters>(defaultAdvancedFilters);
 const [reportFilters,setReportFilters]=useState<ReportFilters>(emptyReportFilters);
 const [compared,setCompared]=useState<ComparedJob[]>([]),[compareOpen,setCompareOpen]=useState(false);
 useEffect(()=>{setCompared([]);setCompareOpen(false)},[token]);
 useEffect(()=>{if(compared.length<2)setCompareOpen(false)},[compared.length]);
 const [lastBrowseFacets,setLastBrowseFacets]=useState<Data['facets']>(undefined);
 const [syncInfo,setSyncInfo]=useState<SyncInfo|null>(null);
 const snapshot=syncInfo?.state==='current'||syncInfo?.state==='aging'?syncInfo.lastSnapshotAt:null;
 useEffect(()=>{
   setSyncInfo(null);
   if(!token)return;
   let stopped=false, busy=false,lastCheck=0;
   const controller=new AbortController();
   const refresh=async()=>{
     if(stopped||busy||document.hidden||Date.now()-lastCheck<30000)return;
     busy=true;lastCheck=Date.now();
     try{
       const r=await fetch('/api/sync-status',{cache:'no-store',credentials:'same-origin',signal:controller.signal});
       if(!r.ok||!isJson(r.headers.get('content-type')))throw Error('Status unavailable');
       const x=await r.json();
       if(!stopped)setSyncInfo(parseSyncInfo(x,readBackend(r.headers.get('X-Tracker-Backend'))));
     }catch{if(!stopped)setSyncInfo({lastSnapshotAt:null,state:'unavailable',backend:'unknown'})}finally{busy=false}
   };
   void refresh();
   const timer=window.setInterval(refresh,300000);
   window.addEventListener('focus',refresh);
   document.addEventListener('visibilitychange',refresh);
   return()=>{stopped=true;controller.abort();window.clearInterval(timer);window.removeEventListener('focus',refresh);document.removeEventListener('visibilitychange',refresh)};
 },[token]);
 const login=useRef<HTMLDivElement>(null);
 const editBase=useRef<Row|null>(null);
 function openEdit(row:Row){if(!data||loadedKey!==pathFor(view))return;editBase.current={...row};setEdit({...row});setError('')}
 const pagesCache=useRef(new PageRequests<Data>());
 const forceReload=useRef(false);
 const observedSnapshot=useRef<{account:string;stamp:string|null}>({account:'',stamp:null});
 const refreshState=useRef(new RefreshState<Data>());
 const [debouncedQuery,setDebouncedQuery]=useState('');
 useEffect(()=>{if(query===debouncedQuery)return;const timer=window.setTimeout(()=>{setDebouncedQuery(query);if(view==='jobs')setPage(0)},250);return()=>window.clearTimeout(timer)},[query,debouncedQuery,view]);
 const pathFor=(v:string)=>v==='jobs'?browseJobsPath(page,debouncedQuery,company,location,status,sort,advanced):v==='saved'?'/api/jobs?saved=true':'/api/views/'+(['board','planner','dashboard'].includes(v)?'applications':v);
 const cacheable=(v:string)=>!['saved','applications','board','planner','dashboard'].includes(v);
 function clearPages(){pagesCache.current.clear();refreshState.current.clear();setLastBrowseFacets(undefined)}
 function cachedPage(v:string){return cacheable(v)?pagesCache.current.fresh(pathFor(v))?.data||null:null}
 useEffect(()=>{
  if(observedSnapshot.current.account!==token)observedSnapshot.current={account:token,stamp:null};
  if(!token||!snapshot||saving||edit||dragged||loading)return;
  const previous=observedSnapshot.current.stamp;
  if(previous&&!newerSnapshot(previous,snapshot))return;
  observedSnapshot.current.stamp=snapshot;
  if(previous){
   // A new complete generation is already available on the normal read path.
   // Do not turn background refresh into an authoritative Sheets reload.
   pagesCache.current.clear();setRevision(v=>v+1);
  }
 },[token,snapshot,saving,edit,dragged,loading]);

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
  const body=await r.json();
  if(body&&typeof body==='object'&&Array.isArray(body.rows))return {...body,transport:readBackend(r.headers.get('X-Tracker-Backend'))};
  return body;
 }
 useEffect(()=>{
  if(!token)return;
  let active=true;
  const key=pathFor(view),cache=pagesCache.current,epoch=cache.epoch;
  const force=forceReload.current;forceReload.current=false;
  const allowed=cacheable(view);
  const previous=(allowed?cache.peek(key)?.data:undefined)??refreshState.current.previous(token,key)??null;
  const fresh=allowed&&!force?cache.fresh(key):undefined;
  setError('');
  if(fresh){refreshState.current.remember(token,key,fresh.data,fresh.at);setData(fresh.data);setLoadedKey(key);setLoading(false);return}
  refreshState.current.attempt(token,key);
  setLoading(true);setLoadedKey('');setData(previous);
  // Only explicit reload bypasses both cache layers; regular navigation shares
  // pending GETs, allowing fast back-and-forth without duplicate requests.
  const url=force?key+(key.includes('?')?'&':'?')+'refresh=true':key;
  cache.request(key,signal=>api(url,{},signal),allowed,force).then(d=>{
   if(active&&epoch===cache.epoch){refreshState.current.remember(token,key,d);setData(d);setLoadedKey(key);setDetail(old=>old?.job_key?(d.rows.find(r=>r.job_key===old.job_key&&r.company===old.company)||null):old)}
  }).catch(e=>{if(active&&epoch===cache.epoch)setError(previous?'Could not refresh. Showing the last loaded results. Reload to try again.':e instanceof Error?e.message:'Request failed')})
  .finally(()=>{if(active&&epoch===cache.epoch)setLoading(false)});
  return()=>{active=false};
 },[token,view,revision,view==='jobs'?pathFor(view):'']);
 // Refresh only while visible; do not interrupt edits or in-flight requests.
 useEffect(()=>{
  if(!token||saving||edit||loading||dragged)return;
  const refresh=()=>{
   const key=pathFor(view);
   if(document.visibilityState==='visible'&&navigator.onLine!==false&&(!cacheable(view)||!pagesCache.current.fresh(key))&&refreshState.current.due(token,key)){
    refreshState.current.attempt(token,key);setRevision(v=>v+1);
   }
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
 const reportView=reportViews.has(view),today=utcToday();
 const filtered=useMemo(()=>{
  if(data?.total!==undefined)return rows; // server filtered and paginated
  const terms=queryTerms(query);
  return searchIndex.filter(({row:r,text})=>discoveryEligible(r,view,today)&&(!location||r.location===location)&&(!company||r.company===company)&&(!status||statusOf(r)===status)&&
   (reportView?terms.every(term=>text.includes(term))&&matchesReport(r,view,reportFilters,today):(!query||text.includes(query.toLowerCase()))))
   .map(({row})=>row).sort((a,b)=>reportView?reportOrder(a,b,sort,view,today):sort==='recent'?(b.posted_date||'').localeCompare(a.posted_date||''):sort==='score'?Number(b.match_score||b.resume_skill_match_pct||0)-Number(a.match_score||a.resume_skill_match_pct||0):sort==='company'?(a.company||'').localeCompare(b.company||''):0);
 },[data,rows,searchIndex,location,company,status,query,sort,reportView,view,reportFilters,today]);
 const total=data?.total??filtered.length;
 const pages=Math.max(1,Math.ceil(total/20));
 const shownRows=useMemo(()=>data?.total!==undefined?filtered:filtered.slice(page*20,page*20+20),[data,filtered,page]);
 const split=wide&&layout==='list'&&discoveryViews.has(view);
 const selectionKey=JSON.stringify([view,page,query,company,location,status,sort,advanced,reportFilters]);
 const listScroll=useRef<HTMLDivElement>(null);
 useEffect(()=>{if(listScroll.current)listScroll.current.scrollTop=0},[selectionKey]);
 const displayedDetail=selectedJob(shownRows,detail,split,dismissedSelection===selectionKey,loading&&!data);
 function closeDetails(){setDetail(null);setDismissedSelection(selectionKey)}
 function openDetails(row:Row){setDismissedSelection('');setDetail(row)}
 function changePage(next:number){setDetail(null);setPage(next)}

 useEffect(()=>{if(data&&!loading)setPage(p=>Math.min(p,pages-1))},[pages,data,loading]);
 function switchView(v:string){
  if(v===view||saving||edit)return;
  setFiltersOpen(false);setToolsOpen(false);
  const nextData=v==='jobs'?pagesCache.current.fresh(browseJobsPath(0,'','','','','default'))?.data||null:cachedPage(v);
  setLoadedKey('');setData(nextData);setLoading(!nextData);setView(v);setDismissedSelection('');setPlannerMode('attention');setPlannerLimit(20);setQuery('');setDebouncedQuery('');setCompany('');setStatus('');setPage(0);setEdit(null);setDetail(null);setLocation('');setSort('default');setAdvanced(defaultAdvancedFilters);setReportFilters(emptyReportFilters);setNotice('');
 }
 async function save(){if(!edit)return;setSaving(true);setError('');try{const original=editBase.current;const patch=Object.fromEntries(fields.filter(f=>(edit[f]||'')!==(original?.[f]||'')).map(f=>[f,edit[f]||'']));if(!Object.keys(patch).length){setEdit(null);return}await api('/api/applications',{method:'PATCH',body:JSON.stringify({job_key:edit.job_key,fields:patch,expected_fields:Object.fromEntries(Object.keys(patch).map(f=>[f,original?.[f]||'']))})});clearPages();setData(d=>d?{...d,rows:d.rows.map(r=>r.job_key===edit.job_key?{...r,...patch}:r)}:d);setEdit(null);setRevision(v=>v+1)}catch(e){setError(e instanceof Error?e.message:'Save failed')}finally{setSaving(false)}}
 async function changeStatus(r:Row,next:string){if(saving||loading||!data||loadedKey!==pathFor(view))return;setSaving(true);setError('');setNotice('');try{const result=await api('/api/jobs/status',{method:'PATCH',body:JSON.stringify({company:r.company,job_key:r.job_key,expected_status:r.tracking_status||'New',tracking_status:next})});clearPages();setDetail(null);setPage(0);setRevision(v=>v+1);setNotice(result.register_pending?'Saved to Sheets. Application register updates on the next scheduled sync.':'Status saved to Google Sheets.')}catch(e){setError(e instanceof Error?e.message:'Update failed')}finally{setSaving(false)}}
 if(restoring||startupError)return <main className="signin"><section className="panel"><div className="brand">JT / Job Tracker</div><h1>{startupError?'Reconnect to Job Tracker':'Getting your workspace ready'}</h1>{startupError?<><p role="alert">{startupError}</p><button onClick={retryStartup}>Try again</button></>:<div role="status"><p>{startupAttempt>0?'Waiting for the server to wake up…':'Connecting securely…'} The free backend may need around a minute after inactivity. </p><progress aria-label="Connecting to Job Tracker"/><small>Keep this page open. Your jobs and application data remain private.</small></div>}</section></main>;
 if(!token)return <main className="signin"><section className="panel"><div className="brand">JT / Job Tracker</div><h1>Your next opportunity starts here.</h1><p>Private access to your job search and applications.</p><div ref={login}/>{error&&<><p role="alert" className="error">{error}</p><button onClick={retryStartup}>Try again</button></>}</section></main>;
 
 const canTrack=['jobs','saved'].includes(view);
 const readReady=!!data&&loadedKey===pathFor(view);
 const mark=(r:Row)=><CompanyMark key={r.company||'JT'} company={r.company||''}/>;
 const score=(r:Row)=>{
  const fit=reportSkillFit(r);
  return view==='jobs'||view==='saved'?
   <>{fit!==undefined?<span className="pill">{fit}% resume fit</span>:<small>Resume fit unavailable</small>}{r.match_score&&<small>Keyword score: {r.match_score}</small>}</>:
   reportScore(r,view)!==undefined?<span className="pill">{reportScore(r,view)} match</span>:null;
 };
 function clearFilters(){setDismissedSelection('');setQuery('');setDebouncedQuery('');setCompany('');setLocation('');setStatus('');setSort('default');setAdvanced(defaultAdvancedFilters);setReportFilters(emptyReportFilters);setPage(0);setDetail(null)}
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
    <label>Compensation<select value={advanced.salaryOnly?'stated':'any'} onChange={e=>changeAdvanced('salaryOnly',e.target.value==='stated')}><option value="any">Any compensation</option><option value="stated">Salary information stated</option></select></label>
    <label>Employment evidence<select value={advanced.employment||''} onChange={e=>changeAdvanced('employment',e.target.value)}><option value="">Any type</option>{['full-time','part-time','contract','internship','unknown'].map(type=><option key={type} value={type}>{type==='unknown'?'Not specified':type}{facets?.employment_counts?.[type]!==undefined?' ('+facets.employment_counts[type]+')':''}</option>)}</select></label>
    <label>Work arrangement<select value={advanced.remoteOnly?'remote':'any'} onChange={e=>changeAdvanced('remoteOnly',e.target.value==='remote')}><option value="any">Any arrangement</option><option value="remote">Marked remote</option></select></label>
   </div>
   <SalaryRangeFilters value={advanced.salaryRange} counts={facets?.salary_periods} onApply={range=>changeAdvanced('salaryRange',range)}/>
  </details>
  <SavedSearches key={token} account={token} settings={{query,company,location,status,sort,advanced}} onApply={applySearch}/>
  <small>All words in your search must match. Resume fit uses stored skill evidence, not hiring probability; sponsorship must be confirmed on the official listing.</small>
 </section>;
 const exportReady=!!data&&!loading&&!saving&&!error&&loadedKey===pathFor(view)&&(view!=='jobs'||query===debouncedQuery);
 const appExport=['applications','planner','board'].includes(view);
 const comparisonEnabled=discoveryViews.has(view);
 const isCompared=(row:Row)=>compared.some(item=>item.id===comparisonId(row));
 const toggleCompared=(row:Row)=>setCompared(old=>compareToggle(old,row,view));
 const filterCount=Number(Boolean(company))+Number(Boolean(location))+Number(Boolean(status))+Number(sort!=='default')+advancedCount+countReportFilters(reportFilters);
 const activeFilters=Boolean(query||filterCount);
 const showControls=view!=='dashboard'&&view!=='companies';
 const showTools=view==='matches'||appExport||['jobs','saved'].includes(view);
 const filterChange=()=>{setPage(0);setDetail(null);setDismissedSelection('')};
 const filters=<div className="filters"><select aria-label="Company" value={company} onChange={e=>{setCompany(e.target.value);filterChange()}}><option value="">All companies</option>{withCurrent(companies,company).map(c=><option key={c}>{c}</option>)}</select>{view!=='planner'&&<select aria-label="Location" value={location} onChange={e=>{setLocation(e.target.value);filterChange()}}><option value="">All locations</option>{withCurrent(locations,location).map(l=><option key={l}>{l}</option>)}</select>}<select aria-label="Status" value={status} onChange={e=>{setStatus(e.target.value);filterChange()}}><option value="">All statuses</option>{withCurrent(statuses,status).map(t=><option key={t}>{t}</option>)}</select>{view!=='planner'&&<select aria-label="Sort" value={sort} onChange={e=>{setSort(e.target.value);filterChange()}}><option value="default">Default order</option><option value="recent">Newest first</option><option value="score">{view==='jobs'?'Keyword score':view==='saved'?'Resume fit':'Match score'}</option>{view==='jobs'&&<option value="recommended">Recommended · resume fit</option>}<option value="company">Company A–Z</option></select>}<button className="clearfilters" onClick={clearFilters} disabled={!activeFilters}><X size={15}/>Clear filters</button></div>;
 return <div className={'app workspace'+(dark?' dark':'')+(collapsed?' collapsed':'')}><WorkspaceNav views={views} view={view} collapsed={collapsed} dark={dark} blocked={saving||!!edit} onCollapse={()=>setCollapsed(v=>!v)} onNavigate={switchView} onTheme={()=>setDark(v=>!v)} onSignOut={async()=>{try{await api('/api/session',{method:'DELETE'});window.google?.accounts.id.disableAutoSelect();clearPages();setToken('');setData(null);setEdit(null);setDetail(null);setError('')}catch(e){setError(e instanceof Error?e.message:'Logout failed')}}}/><main><div className="topbar"><span className="mobile-brand"><span className="brandmark">JT</span>Job Tracker</span>{view!=='dashboard'&&<div className="workspace-search"><Search size={19} aria-hidden="true"/><input aria-label="Search current view" placeholder={view==='companies'?'Search companies, monitoring or sources…':view==='jobs'?'Search title, company, skills…':'Search jobs, companies, skills or notes…'} maxLength={500} value={query} onChange={e=>{setQuery(e.target.value);setDetail(null);if(view!=='jobs')setPage(0)}}/>{query&&<button aria-label="Clear search" onClick={()=>{setQuery('');setDebouncedQuery('');filterChange()}}><X size={17}/></button>}</div>}<span className="avatar" title={token}>{token.slice(0,1).toUpperCase()}</span></div>
 <header className="workspace-heading compact-heading"><h1>{views.find(v=>v[0]===view)?.[1]}</h1>
 <div className="compact-actions">
 {showControls&&<><button className="compact-filter-button" aria-expanded={filtersOpen} aria-controls="job-filter-panel" onClick={()=>{setFiltersOpen(v=>!v);setToolsOpen(false)}}><SlidersHorizontal size={16}/> Filters{filterCount>0&&<span className="filter-number">{filterCount}</span>}</button>
 {!['board','planner'].includes(view)&&<div className="toggle" aria-label="Results layout"><button aria-pressed={layout==='list'} aria-label="List view" title="List view" onClick={()=>{setLayout('list');setDetail(null);setDismissedSelection('')}}><List size={17}/></button><button aria-pressed={layout==='grid'} aria-label="Grid view" title="Grid view" onClick={()=>{setLayout('grid');setDetail(null)}}><Grid size={17}/></button></div>}
 {showTools&&<button className="compact-tools-button" aria-label="More tools" title="More tools" aria-expanded={toolsOpen} aria-controls="job-tools-panel" onClick={()=>{setToolsOpen(v=>!v);setFiltersOpen(false)}}><MoreHorizontal size={19}/></button>}</>}
 <button className="reloadbutton" disabled={loading||saving||!!edit} onClick={()=>{forceReload.current=true;setRevision(v=>v+1)}}><RefreshCw size={16} className={loading?'refreshing':undefined}/> {loading?'Refreshing':'Reload'}</button>
 </div></header>
 {showControls&&<>
 <section id="job-filter-panel" className="compact-filter-panel" aria-label="Job filters" hidden={!filtersOpen}>
 {filters}{advancedFilters}{reportView&&<DiscoveryFilters view={view} value={reportFilters} onChange={next=>{setReportFilters(next);filterChange()}}/>}
 <button className="done-filters" onClick={()=>setFiltersOpen(false)}>Done</button>
 </section>
 {showTools&&<section id="job-tools-panel" className="compact-tools-panel" aria-label="Additional tools" hidden={!toolsOpen}>
 {(appExport||['jobs','saved'].includes(view))&&<CsvExport key={token+':'+view} rows={view==='jobs'?rows:filtered} applications={appExport} scope={view==='jobs'?'Currently loaded job page only':appExport?'All matching application records (not just reminders)':'All matching saved jobs'} disabled={!exportReady}/>}
 {view==='matches'&&<Suspense fallback={null}><MatchAlerts key={token} account={token} rows={rows} ready={exportReady}/></Suspense>}
 </section>}
 {comparisonEnabled&&<JobComparison items={compared} open={compareOpen} onOpen={()=>setCompareOpen(v=>!v)} onRemove={id=>setCompared(old=>old.filter(item=>item.id!==id))} onClear={()=>{setCompared([]);setCompareOpen(false)}}/>}
 {view==='analytics'&&data&&!loading&&<Suspense fallback={<div className="skeleton" aria-label="Loading analytics chart"/>}><AnalyticsSummary rows={filtered}/></Suspense>}
 {view==='planner'&&<ProductivityPanel key={token} account={token} rows={rows} ready={!!data&&!loading&&!error&&loadedKey===pathFor(view)}/>}
 </>}
 {loading&&data&&<small role="status">Refreshing records…</small>}{notice&&<p role="status" className="notice">{notice}</p>}{error&&<p className="error" role="alert">{error}</p>}{view==='dashboard'?<Suspense fallback={<div className="skeleton"/>}><CareerDashboard key={token} account={token} rows={rows} ready={exportReady} onNavigate={switchView} onEdit={openEdit}/></Suspense>:view==='companies'?data?<Suspense fallback={<div className="skeleton" aria-label="Loading company directory"/>}><CompanyDirectory key={token} rows={rows} query={query} onBrowse={name=>{switchView('jobs');setCompany(name);setData(null);setLoading(true)}}/></Suspense>:loading?<div className="skeleton" aria-label="Loading company directory"/>:<p className="empty">Company directory will be available after the next collection refresh. Reload to try again.</p>:<div className={'contentlayout'+(displayedDetail?' hasdetail':'')+(split&&displayedDetail?' discovery-split':'')}><div className="results">{loading&&!data?<div aria-busy="true" aria-label="Loading tracker data">{[1,2,3,4].map(n=><div className="skeleton" key={n}/>)}</div>:view==='planner'?data?<ApplicationPlanner rows={rows} visible={filtered} onEdit={openEdit} disabled={saving||loading||!readReady} mode={plannerMode} setMode={setPlannerMode} limit={plannerLimit} setLimit={setPlannerLimit}/>:<p className="empty">Application data unavailable. Reload to try again.</p>:view==='board'?<div className="board">{[...tracked,'Other'].map(stage=>{const lane=filtered.filter(r=>stage==='Other'?!tracked.includes(statusOf(r)):statusOf(r)===stage);return <section className="lane" data-stage={stage} key={stage} onDragOver={e=>{if(dragged&&stage!=='Other'&&!saving&&!loading)e.preventDefault()}} onDrop={e=>{e.preventDefault();if(dragged&&stage!=='Other'&&!loading&&!saving&&statusOf(dragged)!==stage)changeStatus(dragged,stage);setDragged(null)}}><h2>{stage} <span>{lane.length}</span></h2>{lane.map(r=><article key={r.job_key} draggable={!saving&&!loading&&readReady} onDragStart={e=>{setDragged(r);e.dataTransfer.setData('text/plain',r.job_key)}} onDragEnd={()=>setDragged(null)}><div className="jobidentity">{mark(r)}<div><strong>{r.title}</strong><small><CompanyLink company={r.company} careersUrl={r.careers_url}/></small></div></div><p>{[r.interview_stage,r.next_interview_date,r.follow_up_date].filter(Boolean).join(' · ')}</p><button onClick={()=>openDetails(r)}>Details</button><select aria-label="Move application" disabled={saving||loading||!readReady} value={statusOf(r)} onChange={e=>changeStatus(r,e.target.value)}>{!tracked.includes(statusOf(r))&&<option>{statusOf(r)}</option>}{tracked.map(t=><option key={t}>{t}</option>)}</select><button disabled={loading||saving||!readReady} onClick={()=>openEdit(r)}>Edit notes</button></article>)}</section>})}</div>:!filtered.length?<div className="empty empty-state"><SearchX size={30} aria-hidden="true"/><strong>No matching records</strong><span>Try changing your search or filters.</span>{activeFilters&&<button onClick={clearFilters}>Clear filters</button>}</div>:<><div className="resulthead"><div><strong>{total.toLocaleString()} {discoveryViews.has(view)?'opportunities':'records'}</strong></div><span className="resultpage">Page {page+1} of {pages}</span></div><div ref={listScroll} className={'cards '+layout}>{shownRows.map((r,i)=><JobCard key={(r.job_key||r.company||'row')+':'+i} row={r} active={sameJob(displayedDetail,r)} score={score(r)} status={statusOf(r)} listingUrl={safeUrl(r.job_url)} onSelect={()=>openDetails(r)} onCompare={comparisonEnabled&&comparisonId(r)?()=>toggleCompared(r):undefined} compared={isCompared(r)} compareDisabled={compared.length>=COMPARE_LIMIT&&!isCompared(r)} onSave={canTrack&&canStartTracking(r)?()=>changeStatus(r,r.tracking_status==='Interested'?'New':'Interested'):undefined} onApply={canTrack&&canStartTracking(r)?()=>changeStatus(r,'Applied'):undefined} onEdit={view==='applications'?()=>openEdit(r):undefined} disabled={saving||loading||!readReady}/>)}</div></>}{!['board','planner'].includes(view)&&data&&<footer className="pagination"><button disabled={page===0||loading} onClick={()=>changePage(page-1)}><ChevronLeft size={17}/> Previous</button><span>Page {page+1} of {pages}</span><button disabled={page+1>=pages||loading} onClick={()=>changePage(page+1)}>Next <ChevronRight size={17}/></button></footer>}</div>{displayedDetail&&<JobDetails account={token} row={displayedDetail} score={score(displayedDetail)} listingUrl={safeUrl(displayedDetail.job_url)} onClose={closeDetails} editing={!!edit} actions={canTrack&&canStartTracking(displayedDetail)?<button disabled={saving||loading||!readReady} onClick={()=>changeStatus(displayedDetail,'Applied')}>Mark as applied</button>:['applications','board','planner'].includes(view)?<button disabled={loading||saving||!readReady} onClick={()=>openEdit(displayedDetail)}>Edit application</button>:null}/>}  </div>}</main>{edit&&<div className="overlay"><section className="panel" role="dialog" aria-modal="true" aria-label="Edit application"><h2>{edit.title}</h2>{fields.map(f=><label key={f}>{f.replaceAll('_',' ')}{f==='interview_stage'?<select value={edit[f]||''} onChange={e=>setEdit({...edit,[f]:e.target.value})}>{edit[f]&&!stages.includes(edit[f])&&<option>{edit[f]}</option>}{stages.map(s=><option key={s}>{s}</option>)}</select>:f==='application_notes'?<textarea maxLength={10000} value={edit[f]||''} onChange={e=>setEdit({...edit,[f]:e.target.value})}/>:<input type="date" value={edit[f]||''} onChange={e=>setEdit({...edit,[f]:e.target.value})}/>}</label>)}<div className="actions plannerquick"><button disabled={saving} onClick={()=>setEdit({...edit,follow_up_date:addDays(utcToday(),7)})}>Follow up in 7 days</button><button disabled={saving||!edit.follow_up_date} onClick={()=>setEdit({...edit,follow_up_date:''})}>Clear follow-up date</button></div><small>Date shortcuts update the draft only; save to confirm.</small>{error&&<p role="alert" className="error">{error}</p>}<div className="actions"><button disabled={saving} onClick={()=>setEdit(null)}>Cancel</button><button disabled={saving} onClick={save}>{saving?'Saving…':'Save changes'}</button></div></section></div>}</div>
}
createRoot(document.getElementById('root')!).render(<App/>);


// Register after the app loads; no authentication or data is cached by the worker.
if(import.meta.env.PROD&&'serviceWorker' in navigator){window.addEventListener('load',()=>{void navigator.serviceWorker.register('/sw.js').catch(()=>{})},{once:true})}

