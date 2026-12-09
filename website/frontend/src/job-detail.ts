type Row=Record<string,string>;

export const detailGroups=[
 {title:'Job overview',keys:['location','role_type','seniority','remote','employment_type','salary','sponsorship','experience_required','posted_date','age_days','verification_status','collection_status','status']},
 {title:'Match details',keys:['rank','match_score','skill_match_pct','resume_skill_match_pct','score_basis','match_tier','match_reason','matched_skills','missing_skills','skills_to_review','tech_stack']},
 {title:'Job requirements and evidence',keys:['evidence_quality','responsibilities','qualifications','experience','application_focus']},
 {title:'Application',keys:['tracking_status','application_date','interview_stage','next_interview_date','follow_up_date','application_notes','notes']},
];
const headerKeys=new Set(['company','title','job_url','careers_url']);
export function fieldLabel(key:string){
 return key.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase());
}
export function groupDetails(row:Row,featured:readonly string[]=[]){
 const used=new Set([...headerKeys,...featured]);
 const groups=detailGroups.map(group=>({title:group.title,fields:group.keys.filter(k=>!used.has(k)&&String(row[k]??'').trim()).map(k=>{used.add(k);return {key:k,label:fieldLabel(k),value:String(row[k])}})}));
 const extra=Object.entries(row).filter(([key,value])=>!used.has(key)&&String(value??'').trim()).map(([key,value])=>({key,label:fieldLabel(key),value:String(value)}));
 return [...groups,{title:'Additional details',fields:extra}].filter(g=>g.fields.length);
}
export function locationPreview(location:string){
 const places=location.split(';').map(v=>v.trim()).filter(Boolean);
 return places.length>2?{text:places.slice(0,2).join('; '),remaining:places.length-2}: {text:location,remaining:0};
}
