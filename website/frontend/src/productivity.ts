import {normalizeSalaryRange,type AdvancedFilters} from './job-search.ts';
import type {ApplicationRow} from './application-planner';

export type SearchSettings={query:string;company:string;location:string;status:string;sort:string;advanced:AdvancedFilters};
export type SavedSearch={name:string;settings:SearchSettings};
export const MAX_PRESETS=12;
type Preferences={presets:SavedSearch[];weeklyGoal:number|null};
const empty=():Preferences=>({presets:[],weeklyGoal:null});
const object=(v:unknown):Record<string,unknown>=>v!==null&&typeof v==='object'&&!Array.isArray(v)?v as Record<string,unknown>:{};
const str=(v:unknown,max=500):string=>typeof v==='string'?v.slice(0,max):'';
const choice=(v:unknown,allowed:number[])=>typeof v==='number'&&allowed.includes(v)?v:0;
export function normalizeSearch(value:unknown):SearchSettings{
 const s=object(value), a=object(s.advanced);
 const sort=str(s.sort),salaryRange=normalizeSalaryRange(a.salaryRange);
 return {query:str(s.query),company:str(s.company),location:str(s.location),status:str(s.status),
  sort:['default','recent','score','company','recommended'].includes(sort)?sort:'default',
  advanced:{role:str(a.role,100),skill:str(a.skill,100),sponsorship:str(a.sponsorship,100),remoteOnly:a.remoteOnly===true,
   maxAgeDays:choice(a.maxAgeDays,[0,1,7,14,30]),minMatch:choice(a.minMatch,[0,50,70,80,90,100]),...(salaryRange?{salaryRange}:{}),...(a.salaryOnly===true?{salaryOnly:true}:{}),...(['full-time','part-time','contract','internship','unknown'].includes(str(a.employment))?{employment:str(a.employment)}:{})}};
}
export function normalizeGoal(value:unknown):number|null{
 return typeof value==='number'&&Number.isInteger(value)&&value>=1&&value<=500?value:null;
}
export function decodePreferences(raw:string|null):Preferences{
 if(!raw)return empty();
 try{
  const parsed=object(JSON.parse(raw)), presets:SavedSearch[]=[], names=new Set<string>();
  for(const item of Array.isArray(parsed.presets)?parsed.presets:[]){
   const p=object(item),name=str(p.name,60).trim(),key=name.toLowerCase();
   if(!name||names.has(key)||!p.settings)continue;
   presets.push({name,settings:normalizeSearch(p.settings)});names.add(key);
   if(presets.length===MAX_PRESETS)break;
  }
  return {presets,weeklyGoal:normalizeGoal(parsed.weeklyGoal)};
 }catch{return empty()}
}
export function preferenceKey(account:string){return 'jt-productivity-v1:'+encodeURIComponent(account.trim().toLowerCase())}
// Only explicit preferences are stored, never job records, notes or credentials.
export function readPreferences(storage:Pick<Storage,'getItem'>,account:string):Preferences{
 return decodePreferences(storage.getItem(preferenceKey(account)));
}
export function writePreferences(storage:Pick<Storage,'getItem'|'setItem'>,account:string,patch:Partial<Preferences>):Preferences{
 const next=decodePreferences(JSON.stringify({...readPreferences(storage,account),...patch}));
 storage.setItem(preferenceKey(account),JSON.stringify(next));
 return next;
}
export function addPreset(presets:SavedSearch[],name:string,settings:SearchSettings):SavedSearch[]{
 name=name.trim();
 if(!name||name.length>60)throw Error('Enter a search name of 1–60 characters.');
 if(presets.length>=MAX_PRESETS)throw Error('Preset limit reached. Delete a preset before adding another.');
 if(presets.some(p=>p.name.toLowerCase()===name.toLowerCase()))throw Error('That search name is already used.');
 return [...presets,{name,settings:normalizeSearch(settings)}];
}

// Date-only UTC arithmetic keeps week boundaries aligned with the application planner.
const DAY=86400000;
const dateStamp=(value?:string)=>{
 if(!value||!/^\d{4}-\d{2}-\d{2}$/.test(value)||value.startsWith('0000'))return null;
 const n=Date.parse(value+'T00:00:00Z');
 return Number.isFinite(n)&&new Date(n).toISOString().slice(0,10)===value?n:null;
};
const iso=(n:number)=>new Date(n).toISOString().slice(0,10);
const tracked=new Set(['applied','interview','offer','accepted','rejected','withdrawn']);
export function weeklyActivity(rows:ApplicationRow[],today:string){
 const now=dateStamp(today);
 if(now===null)throw Error('Invalid calendar date');
 const start=now-((new Date(now).getUTCDay()+6)%7)*DAY;
 const days=Array.from({length:7},(_,i)=>({date:iso(start+i*DAY),count:0,future:start+i*DAY>now}));
 const seen=new Set<string>();
 let previous=0,missing=0;
 for(const row of rows){
  if(!row.job_key||seen.has(row.job_key)||!tracked.has((row.tracking_status||'').trim().toLowerCase()))continue;
  seen.add(row.job_key);
  const applied=dateStamp(row.application_date);
  if(applied===null||applied>now){missing++;continue}
  const offset=(applied-start)/DAY;
  if(offset>=0&&offset<7)days[offset].count++;
  else if(offset>=-7&&offset<0)previous++;
 }
 return {days,completed:days.reduce((sum,d)=>sum+d.count,0),previous,missing,start:iso(start),end:iso(start+6*DAY)};
}
export const jobColumns=['company','title','location','posted_date','tracking_status','status','role','tech_stack','resume_skill_match_pct','match_score','job_url'];
export const applicationColumns=['company','title','tracking_status','application_date','interview_stage','next_interview_date','follow_up_date','job_url'];
export function exportColumns(applications:boolean,includeNotes=false){
 return applications?[...applicationColumns,...(includeNotes?['application_notes']:[])]:jobColumns.slice();
}
export function csvCell(value:unknown):string{
 let s=value==null?'':String(value);
 // Spreadsheet formula injection: quote every cell and prefix suspicious leading
 // formula characters, including whitespace/control and full-width variants.
 if(/^[\s\x00-\x1f\x7f]*[=+\-@＝＋－＠]/u.test(s)||/^[\s\x00-\x1f\x7f]*[\t\r\n]/u.test(s))s="'"+s;
 return '"'+s.replaceAll('"','""')+'"';
}
export function rowsCsv(rows:ApplicationRow[],columns:string[]):string{
 return '\uFEFF'+[columns.map(csvCell).join(','),...rows.map(row=>columns.map(k=>csvCell(row[k])).join(','))].join('\r\n')+'\r\n';
}

