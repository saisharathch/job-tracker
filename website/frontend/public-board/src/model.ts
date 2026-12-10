export type Job = {
  id: string; company: string; title: string; location: string; posted_date: string;
  last_seen_at: string; job_url: string; careers_url: string; remote: boolean;
  employment_type: string; salary: string;
};
export type Snapshot = {version: 1; generated_at: string | null; jobs: Job[]};
export const EIGHT_HOURS = 8 * 3600_000;
const text = (v: unknown, n: number) => typeof v === "string" && v.length <= n && !/[\x00-\x1f\x7f<>@]|https?:\/\//i.test(v);
const url = (v: unknown) => {
  if (typeof v !== "string" || v.length > 1000 || /[\s\\%]/.test(v)) return false;
  try { const u = new URL(v); return u.protocol === "https:" && u.hostname.includes(".") && !u.username && !u.password && !u.port && !u.search && !u.hash; } catch { return false; }
};
export function parseSnapshot(raw: unknown): Snapshot {
  if (!raw || typeof raw !== "object") throw new Error("Invalid snapshot");
  const s = raw as Snapshot;
  if (s.version !== 1 || !Array.isArray(s.jobs) || s.jobs.length > 5000 ||
    !(s.generated_at === null ? s.jobs.length === 0 : typeof s.generated_at === "string" && Number.isFinite(Date.parse(s.generated_at)))) throw new Error("Invalid snapshot");
  const ids = new Set<string>();
  for (const j of s.jobs) {
    if (!j || typeof j.id !== "string" || !/^[a-f0-9]{32}$/.test(j.id) || ids.has(j.id) ||
      Object.keys(j).length !== 11 || !text(j.company,100) || !j.company || !text(j.title,180) || !j.title ||
      !text(j.location,600) || !j.location || !text(j.salary,120) || !["","full-time","part-time","contract","internship"].includes(j.employment_type) ||
      typeof j.remote !== "boolean" || !url(j.job_url) || !url(j.careers_url) ||
      typeof j.posted_date !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(j.posted_date) ||
      !Number.isFinite(Date.parse(j.posted_date)) || typeof j.last_seen_at !== "string" || !Number.isFinite(Date.parse(j.last_seen_at))) throw new Error("Invalid listing");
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
export type Filters = {search: string; company: string; remote: boolean; type: string; salary: boolean; days: string; saved: boolean};
export function filterJobs(jobs: Job[], f: Filters, saved: Set<string>, now: number) {
  const terms = f.search.toLowerCase().trim().split(/\s+/).filter(Boolean);
  return jobs.filter(j => {
    const haystack = (j.title + " " + j.company + " " + j.location).toLowerCase();
    return terms.every(t => haystack.includes(t)) && (!f.company || j.company === f.company) &&
      (!f.remote || j.remote) && (!f.type || j.employment_type === f.type) &&
      (!f.salary || !!j.salary) && (!f.saved || saved.has(j.id)) &&
      (!f.days || Math.floor(now / 86400000) - Math.floor(Date.parse(j.posted_date) / 86400000) < Number(f.days));
  });
}
