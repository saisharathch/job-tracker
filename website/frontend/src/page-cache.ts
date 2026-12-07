// Private, session-scoped memory only. No persistent browser or edge cache.
type Entry<T>={data:T,at:number};
type Pending<T>={promise:Promise<T>,controller:AbortController};

export class PageRequests<T>{
 private pages=new Map<string,Entry<T>>();
 private pending=new Map<string,Pending<T>>();
 private generation=0;
 private readonly clock:()=>number;
 private readonly ttl:number;
 private readonly maxPages:number;
 private readonly maxPending:number;
 constructor(clock=()=>Date.now(),ttl=30000,maxPages=24,maxPending=6){
  this.clock=clock;this.ttl=ttl;this.maxPages=maxPages;this.maxPending=maxPending;
 }
 get epoch(){return this.generation}
 peek(key:string,maxAge=60000):Entry<T>|undefined{
  const entry=this.pages.get(key);
  if(!entry)return undefined;
  const now=this.clock();
  if(now-entry.at>=maxAge||new Date(now).toISOString().slice(0,10)!==new Date(entry.at).toISOString().slice(0,10)){
   // Freshness TTL may be shorter than the stale-display window.
   if(maxAge>=60000||new Date(now).toISOString().slice(0,10)!==new Date(entry.at).toISOString().slice(0,10))this.pages.delete(key);
   return undefined;
  }
  this.pages.delete(key);this.pages.set(key,entry);
  return entry;
 }
 fresh(key:string){return this.peek(key, this.ttl)}
 clear(){
  this.generation++;
  this.pages.clear();
  for(const {controller} of this.pending.values())controller.abort();
  this.pending.clear();
 }
 request(key:string,load:(signal:AbortSignal)=>Promise<T>,cacheable:boolean,force=false):Promise<T>{
  if(cacheable&&!force){const entry=this.fresh(key);if(entry)return Promise.resolve(entry.data)}
  const existing=this.pending.get(key);
  if(existing&&!force)return existing.promise;
  if(existing){existing.controller.abort();this.pending.delete(key)}
  while(this.pending.size>=this.maxPending){
   const oldest=this.pending.keys().next().value as string;
   this.pending.get(oldest)?.controller.abort();
   this.pending.delete(oldest);
  }
  const controller=new AbortController(),epoch=this.generation;
  const promise=Promise.resolve().then(()=>load(controller.signal)).then(data=>{
   if(cacheable&&!controller.signal.aborted&&epoch===this.generation){
    this.pages.delete(key);this.pages.set(key,{data,at:this.clock()});
    while(this.pages.size>this.maxPages)this.pages.delete(this.pages.keys().next().value as string);
   }
   return data;
  }).finally(()=>{if(this.pending.get(key)?.promise===promise)this.pending.delete(key)});
  this.pending.set(key,{promise,controller});
  return promise;
 }
}
