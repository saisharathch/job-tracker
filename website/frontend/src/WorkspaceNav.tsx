import React,{useEffect,useState} from 'react';
import {Briefcase,Building2,Search,Bookmark,FileText,ClipboardList,Calendar,Layout,Clock,TrendingUp,BarChart3,CheckCircle2,HelpCircle,Sparkles,ChevronLeft,ChevronRight,Sun,Moon,LogOut,Menu,X,type LucideIcon} from 'lucide-react';

const icons:Record<string,LucideIcon>={dashboard:Layout,matches:Sparkles,jobs:Search,companies:Building2,saved:Bookmark,digest:FileText,applications:Briefcase,planner:Calendar,board:Layout,followups:Clock,insights:TrendingUp,analytics:BarChart3,audit:CheckCircle2,unknown:HelpCircle};
const groups=[{title:'Discover',keys:['dashboard','matches','jobs','companies','saved','digest']},{title:'Track',keys:['applications','planner','board','followups']},{title:'Insights',keys:['insights','analytics','audit','unknown']}];
const mobileKeys=['dashboard','jobs','saved','applications'];
const mobileNames:Record<string,string>={dashboard:'Home',matches:'Matches',jobs:'Jobs',saved:'Saved',applications:'Track'};
type Props={views:string[][];view:string;collapsed:boolean;dark:boolean;onCollapse:()=>void;onNavigate:(view:string)=>void;onTheme:()=>void;onSignOut:()=>void;blocked:boolean};
export default function WorkspaceNav({views,view,collapsed,dark,onCollapse,onNavigate,onTheme,onSignOut,blocked}:Props){
 const [more,setMore]=useState(false);
 useEffect(()=>{if(!more)return;const key=(e:KeyboardEvent)=>{if(e.key==='Escape')setMore(false)};document.addEventListener('keydown',key);return()=>document.removeEventListener('keydown',key)},[more]);
 const choose=(v:string)=>{if(!blocked){onNavigate(v);setMore(false)}};
 const nav=(v:string,label:string,mobile=false)=>{const Icon=icons[v]||ClipboardList;return <button key={v} title={label} aria-label={label} aria-current={view===v?'page':undefined} className={view===v?'selected':''} onClick={()=>choose(v)} disabled={blocked&&view!==v}><Icon size={19} strokeWidth={1.8} aria-hidden="true"/><span className={mobile?'mobilelabel':'navlabel'}>{mobile?mobileNames[v]||label:label}</span></button>};
 const account=<div className="navaccount"><button onClick={onTheme} title={dark?'Light mode':'Dark mode'} aria-label={dark?'Light mode':'Dark mode'}>{dark?<Sun size={18}/>:<Moon size={18}/>}<span className="navlabel">{dark?'Light mode':'Dark mode'}</span></button><button onClick={onSignOut} disabled={blocked} title="Sign out" aria-label="Sign out"><LogOut size={18}/><span className="navlabel">Sign out</span></button></div>;
 return <>
  <aside className="workspace-sidebar"><div className="brand"><span className="brandmark">JT</span><span>Job Tracker<small>Career workspace</small></span></div><button className="collapse" aria-label={collapsed?'Expand sidebar':'Collapse sidebar'} aria-expanded={!collapsed} onClick={onCollapse}>{collapsed?<ChevronRight size={18}/>:<ChevronLeft size={18}/>}<span className="navlabel">Collapse menu</span></button>
   <nav aria-label="Workspace navigation">{groups.map(group=><React.Fragment key={group.title}><small className="navgroup">{group.title}</small>{views.filter(([v])=>group.keys.includes(v)).map(([v,label])=>nav(v,label))}</React.Fragment>)}</nav>{account}
  </aside>
  <nav className="mobile-nav" aria-label="Mobile navigation">{mobileKeys.map(v=>nav(v,views.find(x=>x[0]===v)?.[1]||v,true))}<button aria-expanded={more} aria-controls="mobile-more" className={more||!mobileKeys.includes(view)?'selected':''} onClick={()=>setMore(v=>!v)}>{more?<X size={19}/>:<Menu size={19}/>}<span>More</span></button></nav>
  {more&&<><button className="mobile-more-backdrop" aria-label="Close more navigation" onClick={()=>setMore(false)}/><section className="mobile-more" id="mobile-more" aria-label="More navigation"><div className="mobile-more-head"><strong>Workspace</strong><button aria-label="Close more navigation" onClick={()=>setMore(false)}><X size={21}/></button></div><nav aria-label="Other views">{views.filter(([v])=>!mobileKeys.includes(v)).map(([v,label])=>nav(v,label))}</nav>{account}</section></>}
 </>;
}


