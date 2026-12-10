import React,{useEffect,useRef} from 'react';
import {Columns3,X,ExternalLink} from 'lucide-react';
import CompanyMark from './CompanyMark';
import CompanyLink from './CompanyLink';
import {jobListingUrl} from './career-links';
import {comparisonFields,comparisonValue,COMPARE_LIMIT,type ComparedJob} from './job-comparison';
type Props={items:ComparedJob[];open:boolean;onOpen:()=>void;onRemove:(id:string)=>void;onClear:()=>void};
export default function JobComparison({items,open,onOpen,onRemove,onClear}:Props){
 const heading=useRef<HTMLHeadingElement>(null);
 useEffect(()=>{if(open&&items.length>=2)heading.current?.focus({preventScroll:true})},[open]);
 if(!items.length)return null;
 return <section className="compare-workspace" aria-label="Job comparison">
  <div className="compare-tray"><span className="compare-label"><Columns3 size={18} aria-hidden="true"/> <strong>Compare jobs ({items.length}/{COMPARE_LIMIT})</strong></span>
   <div className="compare-chips">{items.map(item=><button key={item.id} title={item.row.title} onClick={()=>onRemove(item.id)} aria-label={'Remove '+item.row.title+' at '+item.row.company+' from comparison'}><span>{item.row.company} · {item.row.title}</span><X size={14} aria-hidden="true"/></button>)}</div>
   <div className="compare-actions"><button className="compare-open" aria-expanded={open&&items.length>=2} aria-controls={open&&items.length>=2?'comparison-table':undefined} disabled={items.length<2} onClick={onOpen}>{open?'Hide comparison':'Compare selected'}</button><button onClick={onClear}>Clear</button></div>
  </div>
  {items.length<2&&<small className="compare-hint">Select at least two jobs to compare. You can keep selections across search pages.</small>}
  {items.length===COMPARE_LIMIT&&<small className="compare-hint">Comparison is full. Remove one job to add another.</small>}
  {open&&items.length>=2&&<div id="comparison-table" className="compare-content">
   <h2 ref={heading} tabIndex={-1}>Compare opportunities</h2>
   <p>Compare information from the selected listings. Missing evidence is not a negative score. Confirm current details with the employer.</p>
   <div className="compare-scroll" tabIndex={0} role="region" aria-label="Job comparison table, scroll horizontally if needed">
    <table><thead><tr><th scope="col">Job details</th>{items.map(item=><th scope="col" key={item.id}><div className="compare-title"><CompanyMark company={item.row.company||''}/><strong>{item.row.title||'Untitled job'}</strong><CompanyLink company={item.row.company} careersUrl={item.row.careers_url}/>{jobListingUrl(item.row.company,item.row.job_url)&&<a href={jobListingUrl(item.row.company,item.row.job_url)} target="_blank" rel="noopener noreferrer">Official listing <ExternalLink size={12} aria-hidden="true"/></a>}</div></th>)}</tr></thead>
     <tbody>{comparisonFields.map(field=><tr key={field}><th scope="row">{field}</th>{items.map(item=><td key={item.id} className={comparisonValue(item,field)==='Not provided'?'compare-missing':undefined}>{comparisonValue(item,field)}</td>)}</tr>)}</tbody>
    </table>
   </div>
   <small className="compare-hint">Selections last only for this signed-in session. Rank score, keyword score and resume skill fit are different measures.</small>
  </div>}
 </section>
}
