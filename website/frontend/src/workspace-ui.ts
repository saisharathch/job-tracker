export type JobRow=Record<string,string>;
export const discoveryViews=new Set(['matches','jobs','saved','digest','insights','unknown']);
export function sameJob(a:JobRow|null|undefined,b:JobRow|null|undefined){
 if(!a||!b)return false;
 return a===b||Boolean(a.job_key&&b.job_key&&a.job_key===b.job_key&&a.company===b.company);
}
export function selectedJob(rows:JobRow[],explicit:JobRow|null,split:boolean,dismissed:boolean,loading:boolean):JobRow|null{
 if(!split)return explicit;
 if(explicit){const current=rows.find(r=>sameJob(r,explicit));if(current)return current}
 return dismissed||loading?null:rows[0]??null;
}
export function skillPreview(value:string|undefined,limit=5){
 const skills=Array.from(new Set((value||'').split(/[,;|]/).map(s=>s.trim()).filter(Boolean)));
 return {visible:skills.slice(0,limit),remaining:Math.max(0,skills.length-limit)};
}
export function statusTone(status:string){
 const s=status.toLowerCase();
 if(['active','accepted','offer'].includes(s))return 'positive';
 if(['pending verification','interview','interested'].includes(s))return 'attention';
 if(['closed','rejected','withdrawn'].includes(s))return 'negative';
 return 'neutral';
}
export function displayPostingDate(date:string|undefined){
 if(!date)return '';
 if(!/^\d{4}-\d{2}-\d{2}$/.test(date))return date;
 const stamp=new Date(date+'T00:00:00Z');
 if(!Number.isFinite(stamp.getTime())||stamp.toISOString().slice(0,10)!==date)return date;
 return new Intl.DateTimeFormat('en-US',{month:'short',day:'numeric',year:'numeric',timeZone:'UTC'}).format(stamp);
}
export function readPreference(key:string,fallback:string,allowed:string[]){
 try{const value=localStorage.getItem(key);return value&&allowed.includes(value)?value:fallback}catch{return fallback}
}
export function writePreference(key:string,value:string){try{localStorage.setItem(key,value)}catch{/* storage unavailable */}}
