type Row=Record<string,string>;
const stages=['applied','interview','offer','accepted','rejected','withdrawn'] as const;
export function analyticsSummary(rows:Row[]){
 const details=rows.filter(r=>String(r.company||'').trim().toLowerCase()!=='all companies');
 const all=rows.find(r=>String(r.company||'').trim().toLowerCase()==='all companies');
 const source=details.length?details:all?[all]:[];
 const sum=(key:string)=>source.reduce((n,r)=>{const value=Number(r[key]);return n+(Number.isFinite(value)&&value>=0?value:0)},0);
 return {total:sum('total_applications'),due:sum('follow_ups_due'),upcoming:sum('interviews_upcoming'),stages:stages.map(key=>({stage:key[0].toUpperCase()+key.slice(1),count:sum(key)}))};
}
