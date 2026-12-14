import {getApp} from "firebase/app";
import {getAuth} from "firebase/auth";
import {getFirestore,doc,collection,getDoc,getDocs,query,limit,setDoc,deleteDoc} from "firebase/firestore/lite";
import {blankWorkspace,MAX_ITEMS,validProfile,validApplication,validApplicationId,validBookmark} from "./workspace-model";
import type {Workspace,Profile,Application} from "./workspace-model";

// Never select a project or UID supplied by a form or URL.
export function workspaceClient(uid:string) {
 const app=getApp("public-job-tracker");
 const db=getFirestore(app);
 const check=()=>{if(getAuth(app).currentUser?.uid!==uid)throw Error("Account changed");};
 const path=(kind:string,id:string)=>doc(db,"publicWorkspaces",uid,kind,id);
 const read=async(kind:string)=>{check();return getDocs(query(collection(db,"publicWorkspaces",uid,kind),limit(MAX_ITEMS+1)));};
 return {
  async load():Promise<Workspace>{
   check();
   const [p,c,j,a]=await Promise.all([getDoc(path("profile","preferences")),read("companies"),read("jobs"),read("applications")]);
   check();
   if(c.size>MAX_ITEMS||j.size>MAX_ITEMS||a.size>MAX_ITEMS)throw Error("Workspace limit exceeded");
   const data=blankWorkspace();
   if(p.exists()){const value=p.data();if(!validProfile(value))throw Error("Invalid profile");data.profile=value;}
   for(const [kind,snap] of [["companies",c],["jobs",j]] as const){
    for(const item of snap.docs){if(!validBookmark(kind,item.id))throw Error("Invalid bookmark");data[kind].push(item.id);}
   }
   for(const item of a.docs){const value=item.data();if(!validApplicationId(item.id)||!validApplication(value))throw Error("Invalid application");data.applications.push({...value,id:item.id});}
   return data;
  },
  async bookmark(kind:"companies"|"jobs",id:string,on:boolean){
   check();if(!validBookmark(kind,id))throw Error("Invalid bookmark");
   if(on)await setDoc(path(kind,id),{saved:true});else await deleteDoc(path(kind,id));
   check();
  },
  async profile(value:Profile){check();if(!validProfile(value))throw Error("Invalid profile");await setDoc(path("profile","preferences"),value);check();},
  async application(id:string,value:Application){check();if(!validApplicationId(id)||!validApplication(value))throw Error("Invalid application");await setDoc(path("applications",id),value);check();},
  async removeApplication(id:string){check();if(!validApplicationId(id))throw Error("Invalid id");await deleteDoc(path("applications",id));check();}
 };
}
export type WorkspaceClient=ReturnType<typeof workspaceClient>;
