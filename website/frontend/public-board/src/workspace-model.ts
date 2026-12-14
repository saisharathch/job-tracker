export const MAX_ITEMS=100;
export const STATUSES=["Saved","Applied","Interview","Offer","Rejected","Withdrawn"] as const;
export type Status=typeof STATUSES[number];
export type Profile={name:string;role:string;location:string;skills:string};
export type Application={company:string;title:string;status:Status;date:string;notes:string};
export type ApplicationRow=Application&{id:string};
export type Workspace={profile:Profile;companies:string[];jobs:string[];applications:ApplicationRow[]};
export const blankProfile:Profile={name:"",role:"",location:"",skills:""};
export const blankApplication:Application={company:"",title:"",status:"Saved",date:"",notes:""};
export const blankWorkspace=():Workspace=>({profile:{...blankProfile},companies:[],jobs:[],applications:[]});
const isText=(x:unknown,n:number):x is string=>typeof x==="string"&&x.length<=n;
const exact=(x:unknown,keys:string[]):x is Record<string,unknown>=>!!x&&typeof x==="object"&&!Array.isArray(x)&&Object.keys(x).length===keys.length&&keys.every(k=>Object.hasOwn(x,k));
export function validProfile(x:unknown):x is Profile {
 return exact(x,["name","role","location","skills"])&&isText(x.name,80)&&isText(x.role,100)&&isText(x.location,100)&&isText(x.skills,200);
}
export function validApplication(x:unknown):x is Application {
 return exact(x,["company","title","status","date","notes"])&&isText(x.company,100)&&!!x.company.trim()&&isText(x.title,160)&&!!x.title.trim()&&
 STATUSES.includes(x.status as Status)&&isText(x.date,10)&&(!x.date||/^\d{4}-\d{2}-\d{2}$/.test(x.date))&&isText(x.notes,1000);
}
export function validBookmark(kind:"companies"|"jobs",id:string):boolean {
 return kind==="companies"?/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(id)&&id.length<=100:/^[a-f0-9]{32}$/.test(id);
}
export function validApplicationId(id:string):boolean{return /^[a-f0-9-]{36}$/.test(id);}
export function toggleId(items:string[],id:string,on:boolean):string[] {
 if(on){if(items.includes(id))return items;if(items.length>=MAX_ITEMS)throw Error("Limit reached");return [...items,id];}
 return items.filter(x=>x!==id);
}
// Data stays scoped to the SDK-observed UID. Never fall back to another account's result.
export function ownedWorkspace<T extends {uid:string}>(data:T|null,uid:string|undefined):T|null{return uid&&data?.uid===uid?data:null;}
