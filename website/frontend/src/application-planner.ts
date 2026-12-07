export type ApplicationRow = Record<string,string>;
export type ActionKind = 'overdue' | 'due' | 'interview' | 'past-interview' | 'suggested' | 'scheduled';
export type PlannerAction = {row:ApplicationRow; kind:ActionKind; date:string};
export const pipeline = ['Applied','Interview','Offer','Accepted','Rejected','Withdrawn'] as const;
const active = new Set(['applied','interview','offer']);
const DAY = 86400000;
export function dateValue(value?:string):number|null {
 if(!value || !/^\d{4}-\d{2}-\d{2}$/.test(value) || value.startsWith('0000'))return null;
 const stamp=Date.parse(value+'T00:00:00Z');
 return Number.isFinite(stamp)&&new Date(stamp).toISOString().slice(0,10)===value?stamp:null;
}
export function utcToday(now=new Date()):string{return now.toISOString().slice(0,10)}
export function addDays(date:string,days:number):string{
 const stamp=dateValue(date);
 if(stamp===null)throw Error('Invalid calendar date');
 return new Date(stamp+days*DAY).toISOString().slice(0,10);
}
const status=(r:ApplicationRow)=>(r.tracking_status||'').trim().toLowerCase();
const rank:Record<ActionKind,number>={overdue:0,due:1,'past-interview':2,interview:3,suggested:4,scheduled:5};
export function applicationPlan(rows:ApplicationRow[],today:string){
 const now=dateValue(today);
 if(now===null)throw Error('Invalid calendar date');
 const actions:PlannerAction[]=[];
 const counts=Object.fromEntries(pipeline.map(s=>[s,0]));
 let activeCount=0, applied7=0, applied30=0, missing=0;
 for(const row of rows){
  // A malformed register row is not an actionable application.
  if(!row.job_key)continue;
  const state=status(row), stage=pipeline.find(s=>s.toLowerCase()===state);
  if(stage)counts[stage]++;
  const applied=dateValue(row.application_date);
  if(applied===null)missing++;
  else if(applied<=now){
   const age=(now-applied)/DAY;
   if(age<7)applied7++;
   if(age<30)applied30++;
  }
  if(!active.has(state))continue;
  activeCount++;
  const follow=dateValue(row.follow_up_date), interview=dateValue(row.next_interview_date);
  if(follow!==null)actions.push({row,kind:follow<now?'overdue':follow===now?'due':'scheduled',date:row.follow_up_date});
  else if(!row.follow_up_date && state==='applied'&&applied!==null&&now-applied>=7*DAY)
   actions.push({row,kind:'suggested',date:addDays(row.application_date,7)});
  if(interview!==null&&(row.interview_stage||'').trim().toLowerCase()!=='completed'){
   actions.push({row,kind:interview<now?'past-interview':'interview',date:row.next_interview_date});
  }
 }
 actions.sort((a,b)=>rank[a.kind]-rank[b.kind]||a.date.localeCompare(b.date)||a.row.job_key.localeCompare(b.row.job_key));
 const due=actions.filter(a=>a.kind==='overdue'||a.kind==='due').length;
 const interviews7=actions.filter(a=>a.kind==='interview'&&a.date<=addDays(today,7)).length;
 const suggested=actions.filter(a=>a.kind==='suggested').length;
 return {actions,counts,activeCount,applied7,applied30,missing,due,interviews7,suggested};
}
export type ActionFilter='attention'|'interviews'|'followups'|'all';
export function filterActions(actions:PlannerAction[],filter:ActionFilter,today:string){
 return actions.filter(a=>filter==='all'||(filter==='interviews'&&(a.kind==='interview'||a.kind==='past-interview'))||
  (filter==='followups'&&['overdue','due','suggested','scheduled'].includes(a.kind))||
  (filter==='attention'&&(['overdue','due','suggested','past-interview'].includes(a.kind)||(a.kind==='interview'&&a.date<=addDays(today,7)))));
}
