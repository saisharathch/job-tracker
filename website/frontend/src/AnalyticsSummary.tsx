import React from 'react';
import {BarChart,Bar,CartesianGrid,XAxis,YAxis,Tooltip,ResponsiveContainer} from 'recharts';
import {analyticsSummary} from './analytics-summary';
export default function AnalyticsSummary({rows}:{rows:Record<string,string>[]}){
 const stats=analyticsSummary(rows);
 return <section className="analytics-summary" aria-label="Application status overview">
  <div><h2>Application pipeline</h2><p>Current status of applications matching this view.</p></div>
  <div className="analytics-mini">{[['Applications',stats.total],['Follow-ups due',stats.due],['Upcoming interviews',stats.upcoming]].map(([label,value])=><div key={label}><small>{label}</small><strong>{value}</strong></div>)}</div>
  <div className="analytics-chart" aria-hidden="true"><ResponsiveContainer width="100%" height="100%"><BarChart data={stats.stages} margin={{top:10,right:12,left:-16,bottom:10}}><CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="3 3"/><XAxis dataKey="stage" tick={{fontSize:11,fill:'var(--ink)'}} interval={0} angle={-18} height={50}/><YAxis allowDecimals={false} tick={{fontSize:11,fill:'var(--ink)'}}/><Tooltip contentStyle={{background:'var(--panel)',color:'var(--ink)',border:'1px solid var(--border)',borderRadius:8}}/><Bar dataKey="count" name="Applications" fill="var(--accent)" radius={[5,5,0,0]}/></BarChart></ResponsiveContainer></div>
  <div className="analytics-values">{stats.stages.map(s=><span key={s.stage}>{s.stage}: <strong>{s.count}</strong></span>)}</div>
 </section>
}
