// One canonical request key includes every server-side Browse Jobs filter.
export type AdvancedFilters = {
  role: string;
  skill: string;
  sponsorship: string;
  remoteOnly: boolean;
  maxAgeDays: number;
  minMatch: number;
  salaryOnly?: boolean;
  employment?: string;
  salaryRange?: SalaryRange;
};

export type SalaryPeriod = 'annual'|'hourly'|'unspecified';
export type SalaryRange = {period:SalaryPeriod;min?:number;max?:number};
export function normalizeSalaryRange(value:unknown):SalaryRange|undefined {
 if(!value||typeof value!=='object')return undefined;
 const v=value as Partial<SalaryRange>;
 if(v.period!=='annual'&&v.period!=='hourly'&&v.period!=='unspecified')return undefined;
 const valid=(n:unknown):n is number=>typeof n==='number'&&Number.isInteger(n)&&n>=1&&n<=10000000;
 if((v.min!==undefined&&!valid(v.min))||(v.max!==undefined&&!valid(v.max)))return undefined;
 if(v.min===undefined&&v.max===undefined)return undefined;
 if(v.min!==undefined&&v.max!==undefined&&v.min>v.max)return undefined;
 return {period:v.period,...(v.min!==undefined?{min:v.min}:{}),...(v.max!==undefined?{max:v.max}:{})};
}
export const defaultAdvancedFilters: AdvancedFilters = {
  role: '', skill: '', sponsorship: '', remoteOnly: false, maxAgeDays: 0, minMatch: 0,
};

export function browseJobsPath(page: number, query: string, company: string, location: string,
                               status: string, sort: string, filters: AdvancedFilters = defaultAdvancedFilters): string {
  const params = new URLSearchParams({
    limit: '20', offset: String(page * 20), q: [...new Set(query.trim().toLowerCase().split(/\s+/).filter(Boolean))].sort().join(' '),
    company, location, status, sort, role: filters.role, skill: filters.skill,
    sponsorship: filters.sponsorship, remote_only: String(filters.remoteOnly),
    max_age_days: String(filters.maxAgeDays), min_match: String(filters.minMatch),
  });
  if(filters.salaryOnly)params.set('salary_only','true');
  if(filters.employment)params.set('employment',filters.employment);
  const range=normalizeSalaryRange(filters.salaryRange);
  if(range){params.set('salary_period',range.period);if(range.min!==undefined)params.set('salary_min',String(range.min));if(range.max!==undefined)params.set('salary_max',String(range.max))}
  return '/api/jobs?' + params.toString();
}

export function activeAdvancedCount(filters: AdvancedFilters): number {
  return Object.values(filters).filter(Boolean).length;
}

export function validResumeMatch(value: unknown): number | undefined {
  if (value === undefined || value === null || String(value).trim() === '') return undefined;
  const result = Number(value);
  return Number.isFinite(result) && result >= 0 && result <= 100 ? result : undefined;
}

