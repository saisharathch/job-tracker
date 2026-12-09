import React,{useState} from 'react';
import {brandDomain,brandInitials,brandLogoSources} from './brand-logos';

function Logo({company}:{company:string}){
 const sources=brandLogoSources(company);
 const [attempt,setAttempt]=useState(0);
 const [loaded,setLoaded]=useState(false);
 const src=sources[attempt];
 return <span className="companymark" aria-hidden="true">
  <span>{brandInitials(company)}</span>
  {src&&<img key={src} src={src} alt="" loading="lazy" decoding="async" referrerPolicy="no-referrer"
   width={30} height={30} className={loaded?'brandimage loaded':'brandimage'}
   onLoad={()=>setLoaded(true)} onError={()=>{setLoaded(false);setAttempt(attempt+1)}}/>}
 </span>
}
// A different domain gets independent image state. Transient failures do not
// poison all future cards; remounting can retry with browser HTTP caching.
export default function CompanyMark({company}:{company:string}){
 return <Logo key={brandDomain(company)||company} company={company}/>;
}
