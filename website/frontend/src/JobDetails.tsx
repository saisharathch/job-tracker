import React,{useEffect,useRef,useState} from 'react';
import CompanyMark from './CompanyMark';
import CompanyLink from './CompanyLink';
import Preparation from './Preparation';
import {freshness} from './job-freshness';
import {groupDetails,locationPreview} from './job-detail';

type Row=Record<string,string>;
const mobileQuery='(max-width: 1100px)';
export default function JobDetails({account,row,score,listingUrl,onClose,actions,editing}:{account:string,row:Row,score:React.ReactNode,listingUrl:string,onClose:()=>void,actions:React.ReactNode,editing:boolean}){
 const [modal,setModal]=useState(()=>window.matchMedia(mobileQuery).matches);
 const pane=useRef<HTMLElement>(null), body=useRef<HTMLDivElement>(null), close=useRef<HTMLButtonElement>(null), closeFn=useRef(onClose);
 closeFn.current=onClose;
 useEffect(()=>{
  const mq=window.matchMedia(mobileQuery);
  const change=()=>setModal(mq.matches);
  mq.addEventListener('change',change);
  return()=>mq.removeEventListener('change',change);
 },[]);
 useEffect(()=>{
  if(!modal)return;
  const previous=document.activeElement instanceof HTMLElement?document.activeElement:null;
  close.current?.focus({preventScroll:true});
  return()=>{if(previous?.isConnected)previous.focus({preventScroll:true})};
 },[modal]);
 useEffect(()=>{
  if(editing)return;
  const key=(e:KeyboardEvent)=>{
   if(e.key==='Escape'){e.preventDefault();closeFn.current();return}
   if(!modal||e.key!=='Tab'||!pane.current)return;
   const elements=Array.from(pane.current.querySelectorAll<HTMLElement>('a[href],button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),summary,[tabindex="0"]')).filter(el=>el.getClientRects().length>0);
   const first=elements[0],last=elements[elements.length-1];
   if(!first||!last)return;
   if(!pane.current.contains(document.activeElement)||(e.shiftKey&&document.activeElement===first)||(!e.shiftKey&&document.activeElement===last)){e.preventDefault();(e.shiftKey?last:first).focus()}
  };
  document.addEventListener('keydown',key);
  const original=document.body.style.overflow;
  if(modal)document.body.style.overflow='hidden';
  return()=>{document.removeEventListener('keydown',key);if(modal)document.body.style.overflow=original};
 },[modal,editing]);
 useEffect(()=>{if(body.current)body.current.scrollTop=0},[row.job_key,row.company,row.title]);
 const featured=['rank','posted_date','verification_status','tracking_status'].filter(k=>String(row[k]??'').trim());
 const groups=groupDetails(row,featured), evidence=freshness(row);
 return <>
  {modal&&<div className="detailbackdrop" onClick={onClose} aria-hidden="true"/>}
  <section className="detailpane jobdetail" ref={pane} role={modal?'dialog':undefined} aria-modal={modal&&!editing?true:undefined} aria-labelledby="job-detail-title">
   <div className="detailtop">
    <div className="detailhead"><CompanyMark company={row.company||''}/><div><h2 id="job-detail-title">{row.title||row.company||'Record details'}</h2>{row.company&&<CompanyLink company={row.company} careersUrl={row.careers_url}/>}</div><button ref={close} className="detailclose" aria-label="Close details" onClick={onClose}>×</button></div>
    {score&&<div className="detailmatch">{score}</div>}
    {featured.length>0&&<div className="detailfacts">{featured.map(k=><div key={k}><small>{k==='rank'?'Rank':k==='posted_date'?'Posted':k==='verification_status'?'Verification':'Tracking status'}</small><strong>{k==='rank'?'#'+row[k]:row[k]}</strong></div>)}</div>}
   </div>
   <div className="detailbody" ref={body}>
    {row.job_key&&<section className="detailgroup"><h3>{evidence.label}</h3><p>{evidence.detail}</p></section>}
    {row.job_key&&row.company&&<Preparation key={JSON.stringify([row.company,row.job_key])} account={account} row={row}/>}
    {groups.map(group=><section className="detailgroup" key={group.title}><h3>{group.title}</h3><dl>{group.fields.map(field=>{const loc=field.key==='location'?locationPreview(field.value):null;return <div className={'detailfield'+(field.value.length>95||field.key==='location'||field.key==='tech_stack'?' detailwide':'')} key={field.key}><dt>{field.label}</dt><dd>{loc?.remaining?<details className="locationdetails"><summary>{loc.text} · +{loc.remaining} more</summary><span>{field.value}</span></details>:field.value}</dd></div>})}</dl></section>)}
   </div>
   {(listingUrl||actions)&&<div className="detailfooter">{listingUrl&&<a className="applylink" href={listingUrl} target="_blank" rel="noopener noreferrer">View official job listing ↗</a>}{actions}</div>}
  </section>
 </>;
}

