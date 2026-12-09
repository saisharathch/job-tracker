import React from 'react';
import {companyCareerUrl} from './career-links';

export default function CompanyLink({company,careersUrl}:{company?:string,careersUrl?:string}){
 if(!company)return null;
 const url=companyCareerUrl(company,careersUrl);
 return url?<a className="companylink" href={url} target="_blank" rel="noopener noreferrer" title={company+' careers (opens in a new tab)'}>{company}<span aria-hidden="true">↗</span></a>:<span className="companyplain">{company}</span>;
}
