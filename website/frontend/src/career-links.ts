import {normalizeBrand} from './brand-logos.ts';

// Employer career pages and employer-specific ATS boards from tracker/catalog.py,
// config.py, bulk_index.py and workday.py. Never guess /careers from a logo domain.
// Official career page overrides: Smartsheet, Elastic, MongoDB and Walmart.
export const careerPages:Record<string,string> = {
  "abridge": "https://jobs.ashbyhq.com/abridge",
  "achieve": "https://job-boards.greenhouse.io/achieve",
  "affirm": "https://job-boards.greenhouse.io/affirm",
  "airtable": "https://jobs.ashbyhq.com/airtable",
  "algolia": "https://job-boards.greenhouse.io/algolia",
  "amplitude": "https://job-boards.greenhouse.io/amplitude",
  "asana": "https://job-boards.greenhouse.io/asana",
  "ashby": "https://jobs.ashbyhq.com/ashby",
  "attentive": "https://job-boards.greenhouse.io/attentive",
  "attio": "https://jobs.ashbyhq.com/attio",
  "bestbuy": "https://sjobs.brassring.com/TGnewUI/Search/home/HomeWithPreLoad?partnerid=25632&siteid=5649",
  "betterment": "https://job-boards.greenhouse.io/betterment",
  "bigcommerce": "https://job-boards.greenhouse.io/bigcommerce",
  "box": "https://job-boards.greenhouse.io/box",
  "braze": "https://job-boards.greenhouse.io/braze",
  "brex": "https://job-boards.greenhouse.io/brex",
  "carvana": "https://job-boards.greenhouse.io/carvana",
  "chewy": "https://careers.chewy.com/us/en/c/technology-jobs/",
  "chime": "https://job-boards.greenhouse.io/chime",
  "clay": "https://jobs.ashbyhq.com/clay",
  "cloudflare": "https://job-boards.greenhouse.io/cloudflare",
  "confluent": "https://job-boards.greenhouse.io/confluent",
  "contentful": "https://job-boards.greenhouse.io/contentful",
  "costco": "https://careers.costco.com/jobs",
  "coupang": "https://job-boards.greenhouse.io/coupang",
  "coursera": "https://job-boards.greenhouse.io/coursera",
  "cvs": "https://cvshealth.wd1.myworkdayjobs.com/en-US/CVS_Health_Careers",
  "cvshealth": "https://cvshealth.wd1.myworkdayjobs.com/en-US/CVS_Health_Careers",
  "datadog": "https://job-boards.greenhouse.io/datadog",
  "deel": "https://jobs.ashbyhq.com/deel",
  "docusign": "https://job-boards.greenhouse.io/docusign",
  "doordash": "https://job-boards.greenhouse.io/doordash",
  "duolingo": "https://job-boards.greenhouse.io/duolingo",
  "ebay": "https://jobs.ebayinc.com/us/en/c/engineering-jobs",
  "elastic": "https://jobs.elastic.co/",
  "etsy": "https://careers.etsy.com/jobs/search/engineering",
  "faire": "https://job-boards.greenhouse.io/faire",
  "fivetran": "https://job-boards.greenhouse.io/fivetran",
  "flexport": "https://job-boards.greenhouse.io/flexport",
  "flocksafety": "https://jobs.ashbyhq.com/flocksafety",
  "glean": "https://jobs.ashbyhq.com/glean",
  "goodrx": "https://job-boards.greenhouse.io/goodrx",
  "gopuff": "https://job-boards.greenhouse.io/gopuff",
  "gusto": "https://job-boards.greenhouse.io/gusto",
  "headspace": "https://job-boards.greenhouse.io/headspace",
  "healthverity": "https://job-boards.greenhouse.io/healthverity",
  "hims": "https://job-boards.greenhouse.io/himsandhers",
  "himsandhers": "https://job-boards.greenhouse.io/himsandhers",
  "homedepot": "https://careers.homedepot.com/career-areas/technology/",
  "instacart": "https://job-boards.greenhouse.io/instacart",
  "klaviyo": "https://job-boards.greenhouse.io/klaviyo",
  "lendingclub": "https://job-boards.greenhouse.io/lendingclub",
  "linear": "https://jobs.ashbyhq.com/linear",
  "loopreturns": "https://job-boards.greenhouse.io/loopreturns",
  "lowes": "https://talent.lowes.com/us/en/software-engineering-jobs/",
  "lowescompanies": "https://talent.lowes.com/us/en/software-engineering-jobs/",
  "marqeta": "https://job-boards.greenhouse.io/marqeta",
  "mercury": "https://jobs.ashbyhq.com/mercury",
  "mongodb": "https://www.mongodb.com/company/careers/see-jobs",
  "nerdwallet": "https://job-boards.greenhouse.io/nerdwallet",
  "nexhealth": "https://job-boards.greenhouse.io/nexhealth",
  "nordstrom": "https://careers.nordstrom.com/",
  "notion": "https://jobs.ashbyhq.com/notion",
  "nuro": "https://jobs.lever.co/nuro",
  "nutanix": "https://job-boards.greenhouse.io/nutanix",
  "okta": "https://job-boards.greenhouse.io/okta",
  "onemedical": "https://job-boards.greenhouse.io/onemedical",
  "opendoor": "https://job-boards.greenhouse.io/opendoor",
  "oscarhealth": "https://job-boards.greenhouse.io/oscar",
  "oura": "https://job-boards.greenhouse.io/oura",
  "paypal": "https://paypal.wd1.myworkdayjobs.com/en-US/jobs",
  "peloton": "https://job-boards.greenhouse.io/peloton",
  "plaid": "https://job-boards.greenhouse.io/plaid",
  "poshmark": "https://job-boards.greenhouse.io/poshmark",
  "posthog": "https://jobs.ashbyhq.com/posthog",
  "procore": "https://job-boards.greenhouse.io/procore",
  "recharge": "https://job-boards.greenhouse.io/recharge",
  "redfin": "https://job-boards.greenhouse.io/redfin",
  "relativity": "https://job-boards.greenhouse.io/relativity",
  "retool": "https://jobs.ashbyhq.com/retool",
  "ro": "https://job-boards.greenhouse.io/ro",
  "rocketmoney": "https://job-boards.greenhouse.io/rocketmoney",
  "rokt": "https://job-boards.greenhouse.io/rokt",
  "rubrik": "https://job-boards.greenhouse.io/rubrik",
  "samsara": "https://job-boards.greenhouse.io/samsara",
  "servicetitan": "https://job-boards.greenhouse.io/servicetitan",
  "shipbob": "https://job-boards.greenhouse.io/shipbob",
  "shippo": "https://job-boards.greenhouse.io/shippo",
  "shipt": "https://job-boards.greenhouse.io/shipt",
  "smartsheet": "https://www.smartsheet.com/careers-list",
  "sofi": "https://job-boards.greenhouse.io/sofi",
  "springhealth": "https://job-boards.greenhouse.io/springhealth",
  "squarespace": "https://job-boards.greenhouse.io/squarespace",
  "stockx": "https://job-boards.greenhouse.io/stockx",
  "supabase": "https://jobs.ashbyhq.com/supabase",
  "target": "https://corporate.target.com/careers/career-areas/corporate/target-tech",
  "thehomedepot": "https://careers.homedepot.com/career-areas/technology/",
  "therealreal": "https://job-boards.greenhouse.io/therealreal",
  "thredup": "https://job-boards.greenhouse.io/thredup",
  "toast": "https://job-boards.greenhouse.io/toast",
  "udemy": "https://job-boards.greenhouse.io/udemy",
  "upgrade": "https://job-boards.greenhouse.io/upgrade",
  "upstart": "https://job-boards.greenhouse.io/upstart",
  "vercel": "https://jobs.ashbyhq.com/vercel",
  "walmart": "https://careers.walmart.com/us/en/home",
  "walmartglobaltech": "https://careers.walmart.com/us/en/home",
  "walmartlabs": "https://careers.walmart.com/us/en/home",
  "warbyparker": "https://job-boards.greenhouse.io/warbyparker",
  "wayfair": "https://www.wayfair.com/careers/jobs/?teamIds=1",
  "wealthfront": "https://job-boards.greenhouse.io/wealthfront",
  "whoop": "https://job-boards.greenhouse.io/whoop",
  "yelp": "https://job-boards.greenhouse.io/yelp",
  "yotpo": "https://job-boards.greenhouse.io/yotpo",
  "zipline": "https://jobs.lever.co/zipline"
};

export function safeCareerUrl(value:string|undefined):string|undefined {
 if(!value)return undefined;
 try {
  const u=new URL(value);
  return u.protocol==='https:'&&!u.username&&!u.password?u.href:undefined;
 } catch {return undefined}
}
export function companyCareerUrl(company:string,configured?:string):string|undefined {
 const keys=[normalizeBrand(company),normalizeBrand(company.trim().replace(/(?:[\s,]+)(?:inc\.?|incorporated|corp\.?|corporation|llc|ltd\.?|limited|plc)\s*$/i,''))];
 for(const key of keys) {
  if(Object.prototype.hasOwnProperty.call(careerPages,key))return careerPages[key];
 }
 return safeCareerUrl(configured);
}

// Present Walmart's employer-hosted requisition page rather than the ATS
// mirror. Both URLs use the same R-number; do not alter stored IDs or URLs.
export function jobListingUrl(company:string|undefined,raw:string|undefined):string {
 try {
  const u=new URL(raw||'');
  if(!['http:','https:'].includes(u.protocol)||u.username||u.password)return '';
  const key=normalizeBrand((company||'').replace(/(?:[\s,]+)(?:inc\.?|incorporated|corp\.?|corporation|llc|ltd\.?|limited|plc)\s*$/i,''));
  if(['walmart','walmartglobaltech','walmartlabs'].includes(key)&&
     u.protocol==='https:'&&!u.port&&u.hostname==='walmart.wd504.myworkdayjobs.com'){
   const match=u.pathname.match(/^\/(?:[a-z]{2}-[a-z]{2}\/)?WalmartExternal\/job\/(?:[^/]+\/)+[^/]+_(R-\d+)\/?$/i);
   if(match)return 'https://careers.walmart.com/us/en/jobs/'+match[1].toUpperCase();
  }
  return u.href;
 }catch{return ''}
}
