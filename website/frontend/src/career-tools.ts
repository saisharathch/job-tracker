import {applicationPlan,dateValue,addDays,type ApplicationRow} from './application-planner.ts';
import {validResumeMatch} from './job-search.ts';
export const preparationSteps=['Read the official job description','Confirm availability, location and eligibility','Review required skills and missing evidence','Tailor resume to the role','Prepare relevant project examples','Review application before submitting'] as const;
export type Lead={title:string;url:string;company:string};
export type Contact={name:string;company:string;link:string};
export function safeWebUrl(value:string){
 try{const u=new URL(value);return ['http:','https:'].includes(u.protocol)&&!u.username&&!u.password?u.href:''}catch{return ''}
}
const clean=(v:unknown,max:number)=>typeof v==='string'?v.trim().slice(0,max):'';
export function normalizeLead(value:unknown):Lead|null{
 if(!value||typeof value!=='object')return null;
 const v=value as Partial<Lead>,url=safeWebUrl(clean(v.url,2000)),title=clean(v.title,200);
 return url&&title?{url,title,company:clean(v.company,100)}:null;
}
export function importLeads(raw:string,existing:Lead[]):Lead[]{
 if(raw.length>200000)throw Error('Import is too large.');
 const value:unknown=JSON.parse(raw);
 if(!Array.isArray(value)||value.length>100)throw Error('Choose an export containing up to 100 leads.');
 const map=new Map(existing.map(l=>[l.url,l]));
 for(const item of value){const lead=normalizeLead(item);if(!lead)throw Error('Invalid job lead. Use a title and HTTP(S) URL.');map.set(lead.url,lead)}
 if(map.size>100)throw Error('Remove existing leads to stay within the 100-lead limit.');
 return [...map.values()];
}
export function normalizeContact(value:unknown):Contact|null{
 if(!value||typeof value!=='object')return null;
 const v=value as Partial<Contact>,name=clean(v.name,100),company=clean(v.company,100),raw=clean(v.link,2000),link=raw?safeWebUrl(raw):'';
 return name&&company&&(!raw||link)?{name,company,link}:null;
}
export const localKey=(account:string,section:string)=>'jt-career-v1:'+encodeURIComponent(account.trim().toLowerCase())+':'+section;
export function readLocal<T>(account:string,section:string,fallback:T):T{
 try{const raw=localStorage.getItem(localKey(account,section));return raw?JSON.parse(raw) as T:fallback}catch{return fallback}
}
export function writeLocal<T>(account:string,section:string,value:T){localStorage.setItem(localKey(account,section),JSON.stringify(value))}
export function skillEvidence(row:ApplicationRow){
 const parse=(s:string|undefined)=>[...new Set((s||'').split(/[,;|]/).map(x=>x.trim()).filter(x=>x&&!['none','n/a','not specified','not provided'].includes(x.toLowerCase())))];
 return {fit:validResumeMatch(row.resume_skill_match_pct)??validResumeMatch(row.skill_match_pct),matched:parse(row.matched_skills),gaps:parse(row.missing_resume_skills||row.missing_skills||row.skills_to_review)};
}
export function newMatchRows(rows:ApplicationRow[],since:string,today:string,min:number){
 const start=dateValue(since),end=dateValue(today);
 if(start===null||end===null)return [];
 return rows.filter(r=>{const posted=dateValue(r.posted_date),score=validResumeMatch(r.match_score);return posted!==null&&posted>=start&&posted<=end&&score!==undefined&&score>=min&&!['closed','excluded'].includes((r.verification_status||r.status||'').toLowerCase())});
}
export function outreachDraft(contact:Contact,title:string,kind:'intro'|'followup'){
 const first=contact.name.split(/\s+/)[0],role=title.trim()||'a software engineering opportunity';
 return kind==='intro'?`Hi ${first},\n\nI'm exploring ${role} at ${contact.company}. I'd appreciate any guidance on the team or the application process. Thank you for your time!\n\nBest regards`:`Hi ${first},\n\nI wanted to follow up on my interest in ${role} at ${contact.company}. Please let me know if there is anything else I can provide. Thank you for your time.\n\nBest regards`;
}
const icsText=(s:string)=>s.replaceAll('\\','\\\\').replace(/\r\n|\r|\n/g,'\\n').replaceAll(',','\\,').replaceAll(';','\\;');
function fold(line:string){
 const enc=new TextEncoder();let result='',part='';
 for(const ch of line){if(enc.encode(part+ch).length>75){result+=part+'\r\n';part=' '}part+=ch}
 return result+part;
}
export function interviewCalendar(rows:ApplicationRow[],today:string,now=new Date()){
 const events=applicationPlan(rows,today).actions.filter(a=>a.kind==='interview'||a.kind==='scheduled'||a.kind==='due'||a.kind==='overdue');
 const stamp=now.toISOString().replace(/[-:]/g,'').replace(/\.\d{3}/,'');
 const lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Job Tracker//Career Calendar//EN','CALSCALE:GREGORIAN'];
 for(const e of events){
  const label=e.kind==='interview'?'Interview':'Follow-up';
  lines.push('BEGIN:VEVENT','UID:'+encodeURIComponent(e.row.job_key)+'-'+label+'-'+e.date+'@jobtracker.local','DTSTAMP:'+stamp,'DTSTART;VALUE=DATE:'+e.date.replaceAll('-',''),'DTEND;VALUE=DATE:'+addDays(e.date,1).replaceAll('-',''),'SUMMARY:'+icsText(label+': '+(e.row.title||'Application')+' — '+(e.row.company||'')),'END:VEVENT');
 }
 lines.push('END:VCALENDAR');return lines.map(fold).join('\r\n')+'\r\n';
}
