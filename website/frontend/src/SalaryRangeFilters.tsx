import React,{useEffect,useState} from 'react';
import {normalizeSalaryRange,type SalaryPeriod,type SalaryRange} from './job-search';

const labels:Record<SalaryPeriod,string>={annual:'Annual (explicit)',hourly:'Hourly (explicit)',unspecified:'Period not stated'};
export default function SalaryRangeFilters({value,onApply,counts}:{value?:SalaryRange;onApply:(range:SalaryRange|undefined)=>void;counts?:Partial<Record<SalaryPeriod,number>>}){
 const [period,setPeriod]=useState<SalaryPeriod>(value?.period||'annual'),[min,setMin]=useState(value?.min?.toString()||''),[max,setMax]=useState(value?.max?.toString()||''),[error,setError]=useState('');
 useEffect(()=>{setPeriod(value?.period||'annual');setMin(value?.min?.toString()||'');setMax(value?.max?.toString()||'');setError('')},[value?.period,value?.min,value?.max]);
 const range=normalizeSalaryRange({period,...(min.trim()?{min:Number(min)}:{}),...(max.trim()?{max:Number(max)}:{})});
 function apply(){
  if(!range){setError('Enter one or two whole-dollar amounts from 1 to 10,000,000; minimum must not exceed maximum.');return}
  setError('');onApply(range);
 }
 function reset(){setPeriod('annual');setMin('');setMax('');setError('');onApply(undefined)}
 return <section className="salary-range" aria-label="Advertised salary range">
  <strong>Advertised salary range (USD / $ as listed)</strong>
  <div className="advancedgrid">
   <label>Pay period<select value={period} onChange={e=>{setPeriod(e.target.value as SalaryPeriod);setError('')}}>{(Object.keys(labels) as SalaryPeriod[]).map(p=><option key={p} value={p}>{labels[p]}{counts?.[p]!==undefined?' · '+counts[p]:''}</option>)}</select></label>
   <label>Minimum ($)<input type="number" min={1} max={10000000} step={1} inputMode="numeric" placeholder={period==='hourly'?'e.g. 50':'e.g. 100000'} value={min} onChange={e=>{setMin(e.target.value);setError('')}}/></label>
   <label>Maximum ($)<input type="number" min={1} max={10000000} step={1} inputMode="numeric" placeholder={period==='hourly'?'e.g. 90':'e.g. 180000'} value={max} onChange={e=>{setMax(e.target.value);setError('')}}/></label>
  </div>
  <div className="actions"><button type="button" onClick={apply}>Apply salary range</button><button type="button" disabled={!value&&!min&&!max&&period==='annual'} onClick={reset}>Clear salary range</button></div>
  {value&&<small role="status">Applied: {labels[value.period]} · {value.min!==undefined?'$'+value.min.toLocaleString():'No minimum'} – {value.max!==undefined?'$'+value.max.toLocaleString():'No maximum'}</small>}
  {error&&<p className="error" role="alert">{error}</p>}
  <small>Matches advertised ranges that overlap your target. Counts reflect all eligible Browse jobs before other filters. No hourly-to-annual or currency conversion; period not stated is separate. Verify pay with the employer.</small>
 </section>
}
