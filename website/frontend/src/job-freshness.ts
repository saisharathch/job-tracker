import {postingStamp,verificationLabel,type Row} from './discovery-filters.ts';
const DAY=86400000;
// Old postings are not necessarily closed. Never infer closure from age or a failed fetch.
export function discoveryEligible(row:Row,view:string,today:string){
 // Cached reports or older API snapshots can still contain unverified Walmart jobs.
 if(['matches','digest','insights','jobs'].includes(view)&&row.company?.trim().toLowerCase()==='walmart'){
  const id=(row.job_key||'').split(':').pop()?.toUpperCase();
  if(!id||!/^R-\d+$/.test(id)||row.job_url!=='https://careers.walmart.com/us/en/jobs/'+id||
     verificationLabel(row).toLowerCase()!=='active')return false;
 }
 if(!['matches','digest','insights'].includes(view))return true;
 const d=postingStamp(row.posted_date),now=postingStamp(today);
 return d!==null&&now!==null&&d<=now&&now-d<30*DAY&&!['closed','excluded'].includes(verificationLabel(row).toLowerCase());
}
export function freshness(row:Row,now=new Date()){
 const status=verificationLabel(row).toLowerCase();
 if(status==='closed'||status==='excluded')return {tone:'negative',label:'Listing '+status,detail:'Check the employer before applying.'};
 const date=postingStamp(row.posted_date),today=postingStamp(now.toISOString().slice(0,10))!;
 if(date!==null&&date<=today&&today-date>=30*DAY)return {tone:'attention',label:'Posted 30+ days ago',detail:'Older posting; availability may have changed.'};
 const observed=row.last_seen?.trim();
 const stamp=observed&&/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}$/.test(observed)?Date.parse(observed.replace(' ','T')+':00Z'):NaN;
 if(Number.isFinite(stamp)&&new Date(stamp).toISOString().slice(0,16).replace('T',' ')===observed&&stamp<=now.getTime()){
  return now.getTime()-stamp>=2*DAY?{tone:'attention',label:'Last seen 2+ days ago',detail:'Last observed '+observed+' UTC. Confirm on the employer site.'}:{tone:'neutral',label:'Recently observed',detail:'Last observed '+observed+' UTC; not a guarantee of availability.'};
 }
 return {tone:'neutral',label:date===null||date>today?'Posting date unknown':'Observation date unavailable',detail:'Check the official listing for current availability.'};
}
