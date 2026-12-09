import {brandDomains} from './brand-domains.ts';

export function normalizeBrand(value:string){
 return value.trim().toLowerCase().replace(/&/g,'and').replace(/[^a-z0-9]/g,'');
}
export function brandDomain(company:string):string|undefined{
 const name=normalizeBrand(company);
 const base=normalizeBrand(company.trim().replace(/(?:[\s,]+)(?:inc\.?|incorporated|corp\.?|corporation|llc|ltd\.?|limited|plc)\s*$/i,''));
 for(const key of [name,base]){
  if(Object.prototype.hasOwnProperty.call(brandDomains,key))return brandDomains[key];
 }
 return undefined;
}
export function brandLogoSources(company:string):string[]{
 const domain=brandDomain(company);
 if(!domain)return [];
 return [
  'https://www.google.com/s2/favicons?domain='+encodeURIComponent(domain)+'&sz=64',
  'https://icons.duckduckgo.com/ip3/'+encodeURIComponent(domain)+'.ico'
 ];
}
export function brandInitials(company:string):string{
 const name=company.trim();
 if(!name)return 'JT';
 return Array.from(name).slice(0,2).join('').toUpperCase();
}
