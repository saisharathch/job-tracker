// One canonical request key includes every server-side Browse Jobs filter.
export type AdvancedFilters = {
  role: string;
  skill: string;
  sponsorship: string;
  remoteOnly: boolean;
  maxAgeDays: number;
  minMatch: number;
};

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
