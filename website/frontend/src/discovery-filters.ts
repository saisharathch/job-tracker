// Client-only report filters. Browse Jobs remains server-paginated.
import {validResumeMatch} from './job-search.ts';
export type Row=Record<string,string>;
export const reportViews=new Set(['matches','saved','digest','insights']);
export type ReportFilters={postedDays:number;minScore:number;activeOnly:boolean;sponsorshipOnly:boolean};
export const emptyReportFilters:ReportFilters={postedDays:0,minScore:0,activeOnly:false,sponsorshipOnly:false};
export const countReportFilters=(f:ReportFilters)=>Object.values(f).filter(Boolean).length;
const DAY=86400000;
export function postingStamp(date:string|undefined):number|null{
 if(!date||!/^\d{4}-\d{2}-\d{2}$/.test(date)||date.startsWith('0000'))return null;
 const stamp=Date.parse(date+'T00:00:00Z');
 return Number.isFinite(stamp)&&new Date(stamp).toISOString().slice(0,10)===date?stamp:null;
}
export function reportScore(row:Row,view:string){
 return validResumeMatch(view==='saved'?row.resume_skill_match_pct:row.match_score);
}
export function reportSkillFit(row:Row){
 return validResumeMatch(row.resume_skill_match_pct)??validResumeMatch(row.skill_match_pct);
}
export function verificationLabel(row:Row){
 // Collection/verification evidence is not the user's tracking status.
 return (row.verification_status||row.status||'').trim();
}
export function matchesReport(row:Row,view:string,filters:ReportFilters,today:string){
 if(filters.postedDays){
  const now=postingStamp(today),posted=postingStamp(row.posted_date);
  if(now===null||posted===null||posted>now||(now-posted)/DAY>=filters.postedDays)return false;
 }
 if(filters.minScore){
  const score=reportScore(row,view);
  if(score===undefined||score<filters.minScore)return false;
 }
 if(filters.activeOnly&&verificationLabel(row).toLowerCase()!=='active')return false;
 if(filters.sponsorshipOnly&&row.sponsorship?.trim().toLowerCase()!=='available (stated)')return false;
 return true;
}
export function queryTerms(query:string){return [...new Set(query.trim().toLowerCase().split(/\s+/).filter(Boolean))]}
export function reportOrder(a:Row,b:Row,sort:string,view:string,today:string){
 const now=postingStamp(today);
 const stamp=(r:Row)=>{const n=postingStamp(r.posted_date);return n===null||now===null||n>now?-1e15:n};
 if(sort==='recent')return stamp(b)-stamp(a);
 if(sort==='score')return (reportScore(b,view)??-1)-(reportScore(a,view)??-1)||stamp(b)-stamp(a);
 if(sort==='company')return (a.company||'').localeCompare(b.company||'');
 return 0;
}
export function canStartTracking(row:Row){
 return Boolean(row.job_key&&row.company&&['new','interested'].includes((row.tracking_status||'New').trim().toLowerCase()));
}
