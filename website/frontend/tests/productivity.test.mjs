import test from 'node:test';
import assert from 'node:assert/strict';
import {normalizeSearch,normalizeGoal,decodePreferences,preferenceKey,readPreferences,writePreferences,addPreset,MAX_PRESETS,weeklyActivity,exportColumns,csvCell,rowsCsv} from '../src/productivity.ts';

const settings={query:'Java software',company:'Target',location:'Remote',status:'New',sort:'recommended',advanced:{role:'Software Engineer',skill:'Java',sponsorship:'Available (stated)',remoteOnly:true,maxAgeDays:7,minMatch:80}};
test('presets retain all search filters and reject duplicate names',()=>{
 const saved=addPreset([],'  Remote  ',settings);
 assert.deepEqual(saved,[{name:'Remote',settings}]);
 assert.throws(()=>addPreset(saved,'remote',settings),/already used/);
 assert.throws(()=>addPreset(saved,'  ',settings),/name/);
 assert.throws(()=>addPreset(Array.from({length:MAX_PRESETS},(_,i)=>({name:String(i),settings})),'Extra',settings),/limit/);
});
test('preferences validate malformed data and bound saved presets',()=>{
 assert.deepEqual(decodePreferences('not JSON'),{presets:[],weeklyGoal:null});
 assert.equal(normalizeGoal(0),null);assert.equal(normalizeGoal(501),null);assert.equal(normalizeGoal(2.5),null);assert.equal(normalizeGoal('5'),null);assert.equal(normalizeGoal(500),500);
 const invalid=normalizeSearch({query:'x'.repeat(800),sort:'bad',advanced:{remoteOnly:'true',maxAgeDays:999,minMatch:99}});
 assert.equal(invalid.query.length,500);assert.equal(invalid.sort,'default');assert.equal(invalid.advanced.remoteOnly,false);assert.equal(invalid.advanced.maxAgeDays,0);assert.equal(invalid.advanced.minMatch,0);
 const parsed=decodePreferences(JSON.stringify({presets:[{name:'same',settings},{name:'SAME',settings},...Array.from({length:20},(_,i)=>({name:String(i),settings}))],weeklyGoal:10}));
 assert.equal(parsed.presets.length,MAX_PRESETS);assert.equal(parsed.presets.filter(p=>p.name.toLowerCase()==='same').length,1);assert.equal(parsed.weeklyGoal,10);
});
test('account-local persistence preserves independent preferences',()=>{
 const map=new Map(),storage={getItem:k=>map.get(k)??null,setItem:(k,v)=>map.set(k,v)};
 const account='One@Example.com';
 writePreferences(storage,account,{presets:addPreset([],'Remote',settings)});
 writePreferences(storage,account,{weeklyGoal:20});
 assert.equal(preferenceKey(account),preferenceKey('one@example.com'));
 assert.deepEqual(readPreferences(storage,account),{presets:[{name:'Remote',settings}],weeklyGoal:20});
 assert.deepEqual(readPreferences(storage,'two@example.com'),{presets:[],weeklyGoal:null});
 writePreferences(storage,account,{weeklyGoal:null});
 assert.equal(readPreferences(storage,account).presets.length,1);
 assert.equal(readPreferences(storage,account).weeklyGoal,null);
 assert.throws(()=>writePreferences({...storage,setItem:()=>{throw Error('quota')}},account,{weeklyGoal:5}),/quota/);
});
const row=(job_key,application_date,tracking_status='Applied')=>({job_key,application_date,tracking_status});
test('UTC calendar week counts distinct dated tracked jobs including terminal statuses',()=>{
 const a=weeklyActivity([row('old','2026-11-29'),row('prev','2026-11-30'),row('prev2','2026-12-06','Rejected'),row('now','2026-12-07'),row('now','2026-12-07'),row('future','2026-12-08'),row('bad','2026-02-30'),row('missing',''),row('new','2026-12-07','New'),row('','2026-12-07')],'2026-12-07');
 assert.equal(a.start,'2026-12-07');assert.equal(a.end,'2026-12-13');assert.equal(a.completed,1);assert.equal(a.previous,2);assert.equal(a.missing,3);
 assert.deepEqual(a.days.map(d=>d.count),[1,0,0,0,0,0,0]);assert.deepEqual(a.days.map(d=>d.future),[false,true,true,true,true,true,true]);
});
test('week crosses calendar year and Sunday is included',()=>{
 const a=weeklyActivity([row('a','2026-12-28','Accepted'),row('b','2027-01-03','Interview')],'2027-01-03');
 assert.equal(a.start,'2026-12-28');assert.equal(a.end,'2027-01-03');assert.equal(a.completed,2);assert.equal(a.days[6].count,1);assert.equal(a.days[6].future,false);
});
test('CSV quotes text and defangs spreadsheet formula prefixes',()=>{
 assert.equal(csvCell('simple'),'"simple"');
 assert.equal(csvCell('a,"b"\nc'),'"a,""b""\nc"');
 for(const risky of ['=SUM(1,2)',' +1','-1','@cmd','\ttext','\nrow','\rrow','\u0000=cmd','＝cmd'])assert.ok(csvCell(risky).startsWith('"\''),JSON.stringify(risky));
 assert.equal(csvCell(undefined),'""');
 const csv=rowsCsv([{company:'Acme, Inc.',title:'"Engineer"',application_notes:'private'}],['company','title']);
 assert.equal(csv,'\uFEFF"company","title"\r\n"Acme, Inc.","""Engineer"""\r\n');
 assert.ok(!csv.includes('private'));
 assert.ok(!exportColumns(true).includes('application_notes'));assert.ok(exportColumns(true,true).includes('application_notes'));assert.ok(!exportColumns(false,true).includes('application_notes'));
});

test('salary ranges survive preset normalization without invalid or invented values',()=>{
 const salaryRange={period:'annual',min:120000,max:180000};
 const filtered={...settings,advanced:{...settings.advanced,salaryRange}};
 assert.deepEqual(normalizeSearch(filtered),filtered);
 assert.equal(normalizeSearch({...filtered,advanced:{...filtered.advanced,salaryRange:{period:'annual',min:180000,max:120000}}}).advanced.salaryRange,undefined);
});
