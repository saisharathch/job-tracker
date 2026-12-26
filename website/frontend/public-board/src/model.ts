export const SKILLS = ["React","Angular","Vue","Next.js","Svelte","Redux","HTML/CSS","TypeScript",
  "JavaScript","Node.js","Express","NestJS","Python","Django","Flask","FastAPI","Java","Spring",
  "Kotlin","Go",".NET/C#","Ruby/Rails","PHP","Rust","SQL/DB","APIs"] as const;
export const LEVELS = ["Intern","Junior","Senior","Staff","Lead","Principal"] as const;
export const TYPES = ["full-time","part-time","contract","internship"] as const;
export type Job = {
  id: string; company: string; title: string; location: string; posted_date: string;
  last_seen_at: string; job_url: string; careers_url: string; remote: boolean;
  employment_type: string; salary: string; skills?: string[]; sponsorship?: ""|"stated"|"unavailable"; level?: string;
};
export type Snapshot = {version: 1|2; generated_at: string | null; jobs: Job[]};
export const EIGHT_HOURS = 8 * 3600_000;
const text = (v: unknown, n: number) => typeof v === "string" && v.length <= n && !/[\x00-\x1f\x7f<>@]|https?:\/\//i.test(v);
const url = (v: unknown) => {
  if (typeof v !== "string" || v.length > 1000 || /[\s\\%]/.test(v)) return false;
  try { const u = new URL(v); return u.protocol === "https:" && u.hostname.includes(".") && !u.username && !u.password && !u.port && !u.search && !u.hash; } catch { return false; }
};
function validDay(value:string) {
  const t=Date.parse(value);
  return Number.isFinite(t) && new Date(t).toISOString().slice(0,10)===value;
}
const BASE_KEYS = ["id","company","title","location","posted_date","last_seen_at","job_url","careers_url","remote","employment_type","salary"];
export function parseSnapshot(raw: unknown): Snapshot {
  if (!raw || typeof raw !== "object") throw new Error("Invalid snapshot");
  const s = raw as Snapshot;
  if (![1,2].includes(s.version) || !Array.isArray(s.jobs) || s.jobs.length > 5000 ||
    !(s.generated_at === null ? s.jobs.length === 0 : typeof s.generated_at === "string" && Number.isFinite(Date.parse(s.generated_at)))) throw new Error("Invalid snapshot");
  if (Object.keys(s).length !== 3) throw new Error("Invalid snapshot fields");
  const keys=s.version===2?[...BASE_KEYS,"skills","sponsorship","level"]:BASE_KEYS;
  const ids = new Set<string>();
  for (const j of s.jobs) {
    if (!j || typeof j.id !== "string" || !/^[a-f0-9]{32}$/.test(j.id) || ids.has(j.id) ||
      Object.keys(j).length !== keys.length || !keys.every(k=>Object.hasOwn(j,k)) ||
      !text(j.company,100) || !j.company || !text(j.title,180) || !j.title ||
      !text(j.location,600) || !j.location || !text(j.salary,120) || !["",...TYPES].includes(j.employment_type as typeof TYPES[number]) ||
      typeof j.remote !== "boolean" || !url(j.job_url) || !url(j.careers_url) ||
      typeof j.posted_date !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(j.posted_date) ||
      !validDay(j.posted_date) || typeof j.last_seen_at !== "string" || !Number.isFinite(Date.parse(j.last_seen_at))) throw new Error("Invalid listing");
    if(s.version===2 && (!Array.isArray(j.skills) || j.skills.length>SKILLS.length || new Set(j.skills).size!==j.skills.length ||
       !j.skills.every(k=>(SKILLS as readonly string[]).includes(k)) || !["","stated","unavailable"].includes(j.sponsorship!) ||
       !["",...LEVELS].includes(j.level as typeof LEVELS[number]))) throw new Error("Invalid public evidence");
    ids.add(j.id);
  }
  return s;
}
export function freshJobs(s: Snapshot, now: number): Job[] {
  const generated = s.generated_at ? Date.parse(s.generated_at) : NaN;
  if (!Number.isFinite(generated) || generated > now || now - generated > EIGHT_HOURS) return [];
  const day = Math.floor(now / 86400000);
  return s.jobs.filter(j => {
    const age = day - Math.floor(Date.parse(j.posted_date) / 86400000);
    const seen = Date.parse(j.last_seen_at);
    return seen <= generated && now - seen <= EIGHT_HOURS && age >= 0 && age < 30;
  });
}
export function inventoryStatus(s:Snapshot|null, now:number, failed=false) {
  if (!s) return {state:failed?"unavailable":"loading",jobs:0,companies:0} as const;
  if (s.generated_at===null) return {state:failed?"unavailable":"unpublished",jobs:0,companies:0} as const;
  const time=Date.parse(s.generated_at);
  if (!Number.isFinite(time)||time>now||now-time>EIGHT_HOURS)
    return {state:"unavailable",jobs:0,companies:0} as const;
  const rows=freshJobs(s,now);
  return {state:rows.length?"current":"empty",jobs:rows.length,
    companies:new Set(rows.map(j=>j.company)).size} as const;
}
export type Workplace = "remote"|"hybrid"|"onsite"|"unknown";
export function workplace(j:Job):Workplace {
  const hybrid=/\bhybrid\b/i.test(j.location);
  const onsite=/\bon[ -]?site\b|\bin[ -]office\b/i.test(j.location);
  if (hybrid && !onsite) return "hybrid";
  if (onsite && !hybrid && !j.remote) return "onsite";
  if (hybrid || onsite) return "unknown";
  return j.remote ? "remote" : "unknown";
}
// Do not annualize hourly compensation or guess the pay period.
export function salaryRange(value:string):{low:number;high:number;period:"year"|"hour"}|null {
  const match=/^(?:USD |US)?\$([\d,.]+k?)(?:\s*[-–—]\s*(?:USD |US)?\$?([\d,.]+k?))?\s*(?:\/|per )?\s*(year|yr|annum|hour|hr)$/i.exec(value.trim());
  if(!match)return null;
  const parse=(v:string)=>/^\d{1,3}(?:,\d{3})+(?:\.\d+)?$|^\d+(?:\.\d+)?k?$/i.test(v)?Number(v.replace(/[,k]/gi,""))*(/k$/i.test(v)?1000:1):NaN;
  const low=parse(match[1]),high=match[2]?parse(match[2]):low;
  if(!Number.isFinite(low)||!Number.isFinite(high)||low<=0||high<low)return null;
  return {low,high,period:/^(hour|hr)$/i.test(match[3])?"hour":"year"};
}
export type Filters = {search: string; company: string; remote: boolean; type: string; salary: boolean; days: string; saved: boolean;
  workplace?: string; minPay?: string; payPeriod?: string; sponsored?: boolean; level?: string; skill?: string};
export const initialFilters:Filters={search:"",company:"",remote:false,type:"",salary:false,days:"",saved:false,workplace:"",minPay:"",payPeriod:"year",sponsored:false,level:"",skill:""};
export function filterJobs(jobs: Job[], f: Filters, saved: Set<string>, now: number) {
  const terms = f.search.toLowerCase().trim().split(/\s+/).filter(Boolean);
  return jobs.filter(j => {
    const haystack = [j.title,j.company,j.location,...(j.skills??[])].join(" ").toLowerCase();
    const pay=f.minPay?salaryRange(j.salary):null;
    return terms.every(t => haystack.includes(t)) && (!f.company || j.company === f.company) &&
      (!f.remote || workplace(j)==="remote") && (!f.workplace || workplace(j)===f.workplace) &&
      (!f.type || j.employment_type === f.type) && (!f.salary || !!j.salary) &&
      (!f.minPay || !!pay && pay.period===(f.payPeriod||"year") && pay.high>=Number(f.minPay)) &&
      (!f.sponsored || j.sponsorship==="stated") && (!f.level || j.level===f.level) &&
      (!f.skill || (j.skills??[]).includes(f.skill)) && (!f.saved || saved.has(j.id)) &&
      (!f.days || Math.floor(now / 86400000) - Math.floor(Date.parse(j.posted_date) / 86400000) < Number(f.days));
  });
}
export function compactLocation(location:string,remote:boolean):string {
  const parts=[...new Set(location.split(/[;|]/).map(s=>s.trim()).filter(Boolean))];
  if(parts.length<=2) return parts.join(" · ") || location;
  if(remote && parts.every(p=>/remote|work at home|work from home/i.test(p)) &&
     parts.every(p=>/united states|\busa\b|\bus\b/i.test(p))) return "Remote · United States";
  return parts.slice(0,2).join(" · ") + " +" + (parts.length-2) + " locations";
}
export function preferenceTerms(value:string):string[] {
  return [...new Set(value.toLowerCase().slice(0,160).split(/[,;\s]+/).map(t=>t.trim()).filter(t=>t.length>=2))].slice(0,12);
}
export function matchingTerms(job:Job,terms:string[]):string[] {
  const words=new Set(job.title.toLowerCase().split(/[^a-z0-9+#.]+/).filter(Boolean));
  return terms.filter(t=>words.has(t));
}
export function orderJobs(jobs:Job[], mode:"latest"|"relevant", terms:string[]):Job[] {
  return [...jobs].sort((a,b)=>{
    const score=mode==="relevant" ? matchingTerms(b,terms).length-matchingTerms(a,terms).length : 0;
    return score || b.posted_date.localeCompare(a.posted_date) || a.id.localeCompare(b.id);
  });
}
// Stored preferences are untrusted, bounded, and never leave the browser.
export function readFilters(raw:unknown):Filters {
  const f=raw&&typeof raw==="object"?raw as Partial<Filters>:{};
  const select=(v:unknown, choices:readonly string[], fallback="")=>typeof v==="string"&&choices.includes(v)?v:fallback;
  return {...initialFilters, search:typeof f.search==="string"?f.search.slice(0,160):"",
    company:typeof f.company==="string"?f.company.slice(0,100):"", days:select(f.days,["","1","7","14"]),
    type:select(f.type,["",...TYPES]), workplace:select(f.workplace,["","remote","hybrid","onsite"]),
    salary:f.salary===true, sponsored:f.sponsored===true, level:select(f.level,["",...LEVELS]),
    skill:select(f.skill,["",...SKILLS]), payPeriod:select(f.payPeriod,["year","hour"],"year"),
    minPay:typeof f.minPay==="string"&&/^\d{1,7}$/.test(f.minPay)?f.minPay:""};
}
export function jobIdFromHash(hash:string):string {
  return /^#job=([a-f0-9]{32})$/.exec(hash)?.[1]??"";
}
