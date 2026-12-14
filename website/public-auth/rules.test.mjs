import {before,after,test} from "node:test";
import {readFileSync} from "node:fs";
import {initializeTestEnvironment,assertFails,assertSucceeds} from "@firebase/rules-unit-testing";
import {doc,setDoc,getDoc,deleteDoc,collection,getDocs,query,limit} from "firebase/firestore";
let env;
const path=(db,uid,kind,id)=>doc(db,"publicWorkspaces",uid,kind,id);
const profile={name:"Test",role:"Engineer",location:"",skills:""};
const application={company:"Example",title:"Engineer",status:"Applied",date:"2026-12-14",notes:"test"};
const id="00000000-0000-4000-8000-000000000001";
before(async()=>{env=await initializeTestEnvironment({projectId:"demo-public-workspace",firestore:{rules:readFileSync("firestore.rules","utf8")}});});
after(async()=>{await env?.cleanup();});
test("owner can manage profile, bookmarks and application; anonymous and other user cannot access",async()=>{
 const a=env.authenticatedContext("alice").firestore(),b=env.authenticatedContext("bob").firestore(),guest=env.unauthenticatedContext().firestore();
 for(const [kind,key,value] of [["profile","preferences",profile],["companies","walmart",{saved:true}],["jobs","a".repeat(32),{saved:true}],["applications",id,application]]){
  await assertSucceeds(setDoc(path(a,"alice",kind,key),value));
  await assertSucceeds(getDoc(path(a,"alice",kind,key)));
  await assertFails(getDoc(path(b,"alice",kind,key)));
  await assertFails(getDoc(path(guest,"alice",kind,key)));
  await assertFails(setDoc(path(b,"alice",kind,key),value));
  await assertFails(deleteDoc(path(b,"alice",kind,key)));
  await assertSucceeds(deleteDoc(path(a,"alice",kind,key)));
 }
});
test("reject unexpected fields, wrong types, malformed IDs and out-of-scope collections",async()=>{
 const a=env.authenticatedContext("alice").firestore();
 await assertFails(setDoc(path(a,"alice","profile","preferences"),{...profile,admin:true}));
 await assertFails(setDoc(path(a,"alice","profile","preferences"),{...profile,name:42}));
 await assertFails(setDoc(path(a,"alice","companies","walmart"),{saved:false}));
 await assertFails(setDoc(path(a,"alice","jobs","fake"),{saved:true}));
 await assertFails(setDoc(path(a,"alice","applications",id),{...application,status:"Admin"}));
 await assertFails(setDoc(path(a,"alice","applications",id),{...application,notes:"x".repeat(1001)}));
 await assertFails(setDoc(doc(a,"private","data"),{saved:true}));
});
test("collection listing requires ownership and bounded query",async()=>{
 const a=env.authenticatedContext("alice").firestore(),b=env.authenticatedContext("bob").firestore();
 const c=db=>collection(db,"publicWorkspaces","alice","companies");
 await assertSucceeds(getDocs(query(c(a),limit(101))));
 await assertFails(getDocs(c(a)));
 await assertFails(getDocs(query(c(a),limit(102))));
 await assertFails(getDocs(query(c(b),limit(101))));
});
