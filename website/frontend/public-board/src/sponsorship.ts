/** Public evidence only; a company or visa category never implies eligibility. */
export const SPONSORSHIP_OPTIONS = [
  {value:"",label:"Any sponsorship status"},
  {value:"stated",label:"Available (employer-stated)"},
  {value:"unavailable",label:"Not available (employer-stated)"},
  {value:"unknown",label:"Unconfirmed or not specified"},
] as const;
export type SponsorshipFilter = typeof SPONSORSHIP_OPTIONS[number]["value"];

export function sponsorshipFilter(value:unknown, legacy:unknown=false):SponsorshipFilter {
  if (SPONSORSHIP_OPTIONS.some(option=>option.value===value)) return value as SponsorshipFilter;
  return legacy===true?"stated":"";
}

export function sponsorshipEvidence(value:unknown):Exclude<SponsorshipFilter,""> {
  return value==="stated"||value==="unavailable"?value:"unknown";
}

export function matchesSponsorship(value:unknown, filter:unknown, legacy:unknown=false):boolean {
  const selected=sponsorshipFilter(filter,legacy);
  return !selected||sponsorshipEvidence(value)===selected;
}

export function sponsorshipLabel(value:unknown, detail=false):string {
  switch(sponsorshipEvidence(value)){
    case "stated": return detail?"Available (stated; confirm role and visa eligibility with employer)":"Sponsorship stated";
    case "unavailable": return detail?"Not available (employer-stated)":"No sponsorship stated";
    default: return detail?"Unconfirmed or not specified; ask the employer":"Sponsorship unconfirmed";
  }
}
