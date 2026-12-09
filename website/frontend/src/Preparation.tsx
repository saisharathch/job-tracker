import React,{useState} from 'react';
import {preparationSteps,readLocal,writeLocal,skillEvidence} from './career-tools';
import {comparisonId} from './job-comparison';
export default function Preparation({account,row}:{account:string;row:Record<string,string>}){
 const key='prep:'+comparisonId(row),[done,setDone]=useState<number[]>(()=>{const raw=readLocal<unknown>(account,key,[]);return Array.isArray(raw)?raw.filter(n=>Number.isInteger(n)&&n>=0&&n<preparationSteps.length):[]}),[error,setError]=useState('');
 const evidence=skillEvidence(row);
 function toggle(index:number){const next=done.includes(index)?done.filter(n=>n!==index):[...done,index];try{writeLocal(account,key,next);setDone(next);setError('')}catch{setError('Browser storage unavailable.')}}
 return <section className="detailgroup prep-checklist"><h3>Application preparation</h3>
  {evidence.fit!==undefined&&<><strong>{evidence.fit}% stored resume fit</strong><progress aria-label="Stored resume skill fit" max={100} value={evidence.fit}/></>}
  <p>{evidence.matched.length?'Matched evidence: '+evidence.matched.join(', '):'Matched skill evidence not provided.'}</p><p>{evidence.gaps.length?'Skills to review: '+evidence.gaps.join(', '):'No explicit skill gaps provided; that does not mean all requirements are met.'}</p><small>Stored skill evidence, not hiring probability or a new resume scan.</small>
  <h4>Checklist ({new Set(done).size}/{preparationSteps.length})</h4>{preparationSteps.map((step,i)=><label key={step}><input type="checkbox" checked={done.includes(i)} onChange={()=>toggle(i)}/>{step}</label>)}
  <small>Checklist choices stay in this browser; no resume is uploaded.</small>{error&&<p role="alert">{error}</p>}
 </section>
}
