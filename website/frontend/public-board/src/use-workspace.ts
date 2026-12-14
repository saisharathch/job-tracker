import {useEffect,useRef,useState} from "react";
import type {WorkspaceClient} from "./workspace-client";
import type {Workspace,Profile,Application} from "./workspace-model";
import {MAX_ITEMS,ownedWorkspace,toggleId} from "./workspace-model";

declare const __PUBLIC_CLOUD_ENABLED__:boolean;
type State={uid:string;data:Workspace|null;busy:boolean;error:string};
export function useWorkspace(uid:string|undefined) {
 const [state,setState]=useState<State|null>(null);
 const [reload,setReload]=useState(0);
 const live=useRef<{uid:string;client:WorkspaceClient;active:boolean}|null>(null);
 const locked=useRef(false);
 useEffect(()=>{
  if(!__PUBLIC_CLOUD_ENABLED__||!uid){setState(null);locked.current=false;return;}
  let active=true;
  locked.current=true;
  setState({uid,data:null,busy:true,error:""});
  void import("./workspace-client").then(async module=>{
   if(!active)return;
   const client=module.workspaceClient(uid);
   live.current={uid,client,active:true};
   const data=await client.load();
   if(active)setState({uid,data,busy:false,error:""});
  }).catch(()=>{if(active)setState({uid,data:null,busy:false,error:"Account workspace unavailable. Check your connection or try refreshing."});})
  .finally(()=>{if(active)locked.current=false;});
  return ()=>{active=false;if(live.current?.uid===uid){live.current.active=false;live.current=null;}};
 },[uid,reload]);
 const current=ownedWorkspace(state,uid);
 const data=current?.data??null;
 const run=async(work:(client:WorkspaceClient,data:Workspace)=>Promise<Workspace>)=>{
  const connection=live.current;
  if(!uid||!data||!connection||connection.uid!==uid||!connection.active||locked.current)return false;
  locked.current=true;setState({uid,data,busy:true,error:""});
  try{
   const next=await work(connection.client,data);
   if(connection.active)setState({uid,data:next,busy:false,error:""});
   return connection.active;
  }catch{if(connection.active)setState({uid,data,busy:false,error:"Could not confirm the change. Refresh your workspace before retrying."});return false;}
  finally{if(connection.active)locked.current=false;}
 };
 return {data,busy:current?.busy??!!uid,error:current?.error??"",refresh:()=>{if(!locked.current||!current?.busy)setReload(n=>n+1);},
  toggle:(kind:"companies"|"jobs",id:string)=>run(async(client,old)=>{
   const on=!old[kind].includes(id);const next=toggleId(old[kind],id,on);
   await client.bookmark(kind,id,on);return {...old,[kind]:next};
  }),
  saveProfile:(profile:Profile)=>run(async(client,old)=>{await client.profile(profile);return {...old,profile};}),
  saveApplication:(id:string,value:Application)=>run(async(client,old)=>{
   if(!old.applications.some(a=>a.id===id)&&old.applications.length>=MAX_ITEMS)throw Error("Limit reached");
   await client.application(id,value);return {...old,applications:[...old.applications.filter(x=>x.id!==id),{...value,id}]};
  }),
  deleteApplication:(id:string)=>run(async(client,old)=>{await client.removeApplication(id);return {...old,applications:old.applications.filter(x=>x.id!==id)};})
 };
}
export type WorkspaceState=ReturnType<typeof useWorkspace>;
