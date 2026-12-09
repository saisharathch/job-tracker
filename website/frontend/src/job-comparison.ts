import {validResumeMatch} from './job-search.ts';
export type ComparisonRow=Record<string,string>;
export type ComparedJob={id:string;view:string;row:ComparisonRow};
export const COMPARE_LIMIT=3;
const fields=['job_key','company','title','job_url','careers_url','location','posted_date','status','verification_status','role_type','seniority','last_seen','remote','employment_type','salary','sponsorship','experience_required','experience','tech_stack','matched_skills','missing_skills','missing_resume_skills','skills_to_review','skill_match_pct','resume_skill_match_pct','match_score','tracking_status'] as const;
export function comparisonId(row:ComparisonRow){
 return row.company?.trim()&&row.job_key?.trim()?JSON.stringify([row.company.trim(),row.job_key.trim()]):'';
}
export function compareToggle(items:ComparedJob[],row:ComparisonRow,view:string):ComparedJob[]{
 const id=comparisonId(row);
 if(!id)return items;
 if(items.some(item=>item.id===id))return items.filter(item=>item.id!==id);
 if(items.length>=COMPARE_LIMIT)return items;
 const snapshot=Object.fromEntries(fields.filter(k=>typeof row[k]==='string').map(k=>[k,row[k]]));
 return [...items,{id,view,row:snapshot}];
}
const value=(v:string|undefined)=>v?.trim()||'Not provided';
function score(v:string|undefined,suffix=''){
 const n=validResumeMatch(v);return n===undefined?'Not provided':String(n)+suffix;
}
export const comparisonFields=[
 'Location','Posted date','Last observed','Verification status','Role type','Seniority','Work arrangement','Employment type','Compensation','Sponsorship','Experience','Rank score','Keyword score','Resume skill fit','Detected skills','Matched skills','Skills to review','Tracking status'
] as const;
export type ComparisonField=typeof comparisonFields[number];
export function comparisonValue(job:ComparedJob,field:ComparisonField){
 const r=job.row,report=['matches','digest','insights'].includes(job.view),browse=['jobs','saved'].includes(job.view);
 switch(field){
  case 'Location':return value(r.location);
  case 'Posted date':return value(r.posted_date);
  case 'Last observed':return value(r.last_seen);
  case 'Verification status':return value(r.verification_status||r.status);
  case 'Role type':return value(r.role_type);
  case 'Seniority':return value(r.seniority);
  case 'Work arrangement':return r.remote?.trim().toLowerCase()==='yes'?'Marked remote':r.remote?.trim().toLowerCase()==='no'?'Not marked remote':value(r.remote);
  case 'Employment type':return value(r.employment_type);
  case 'Compensation':return value(r.salary);
  case 'Sponsorship':return value(r.sponsorship);
  case 'Experience':return value(r.experience_required||r.experience);
  case 'Rank score':return report?score(r.match_score):'Not provided';
  case 'Keyword score':return browse?score(r.match_score):'Not provided';
  case 'Resume skill fit':return score(r.resume_skill_match_pct||r.skill_match_pct,'%');
  case 'Detected skills':return value(r.tech_stack);
  case 'Matched skills':return value(r.matched_skills);
  case 'Skills to review':return value(r.missing_skills||r.missing_resume_skills||r.skills_to_review);
  case 'Tracking status':return value(r.tracking_status);
 }
}
export function comparisonLink(raw:string|undefined){
 try{const url=new URL(raw||'');return ['https:','http:'].includes(url.protocol)&&!url.username&&!url.password?url.href:''}catch{return ''}
}
