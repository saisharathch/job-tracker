// Session-only last successful response and automatic refresh cooldown.
export const AUTO_REFRESH_MS=60_000;
export const LAST_RESULTS_MS=15*60_000;
type Attempt={account:string;key:string;at:number};
type Result<T>=Attempt&{data:T};
export function newerSnapshot(previous:string,next:string){
 const before=Date.parse(previous),after=Date.parse(next);
 return Number.isFinite(before)&&Number.isFinite(after)&&after>before;
}
export class RefreshState<T>{
 private lastAttempt:Attempt|null=null;
 private lastResult:Result<T>|null=null;
 private readonly clock:()=>number;
 constructor(clock=()=>Date.now()){this.clock=clock}
 clear(){this.lastAttempt=null;this.lastResult=null}
 attempt(account:string,key:string){this.lastAttempt={account,key,at:this.clock()}}
 due(account:string,key:string){
  const a=this.lastAttempt;
  return !a||a.account!==account||a.key!==key||this.clock()-a.at>=AUTO_REFRESH_MS;
 }
 remember(account:string,key:string,data:T,at=this.clock()){
  this.lastResult={account,key,data,at};
 }
 previous(account:string,key:string):T|undefined{
  const r=this.lastResult,now=this.clock();
  if(!r||r.account!==account||r.key!==key||now-r.at<0||now-r.at>=LAST_RESULTS_MS||
   new Date(now).toISOString().slice(0,10)!==new Date(r.at).toISOString().slice(0,10))return undefined;
  return r.data;
 }
}
