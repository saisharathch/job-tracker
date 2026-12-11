// Link-only directory from the existing career catalog; no job inventory or endorsement.
export const employers = [
  {
    "name": "Walmart",
    "url": "https://careers.walmart.com/us/en/home"
  },
  {
    "name": "Target",
    "url": "https://corporate.target.com/careers/career-areas/corporate/target-tech"
  },
  {
    "name": "Chewy",
    "url": "https://careers.chewy.com/us/en/c/technology-jobs/"
  },
  {
    "name": "Elastic",
    "url": "https://jobs.elastic.co/"
  },
  {
    "name": "MongoDB",
    "url": "https://www.mongodb.com/company/careers/see-jobs"
  },
  {
    "name": "Smartsheet",
    "url": "https://www.smartsheet.com/careers-list"
  },
  {
    "name": "Braze",
    "url": "https://job-boards.greenhouse.io/braze"
  },
  {
    "name": "Instacart",
    "url": "https://job-boards.greenhouse.io/instacart"
  },
  {
    "name": "Okta",
    "url": "https://job-boards.greenhouse.io/okta"
  },
  {
    "name": "Cloudflare",
    "url": "https://job-boards.greenhouse.io/cloudflare"
  },
  {
    "name": "Datadog",
    "url": "https://job-boards.greenhouse.io/datadog"
  },
  {
    "name": "Home Depot",
    "url": "https://careers.homedepot.com/career-areas/technology/"
  },
  {
    "name": "eBay",
    "url": "https://jobs.ebayinc.com/us/en/c/engineering-jobs"
  },
  {
    "name": "Vercel",
    "url": "https://jobs.ashbyhq.com/vercel"
  },
  {
    "name": "Supabase",
    "url": "https://jobs.ashbyhq.com/supabase"
  }
].sort((a,b)=>a.name.localeCompare(b.name));
export function searchEmployers(query:string) {
  const q=query.toLowerCase().trim();
  return employers.filter(e=>e.name.toLowerCase().includes(q));
}
