// This module is loaded only after explicit account intent or session restoration.
import {initializeApp} from "firebase/app";
import {initializeAuth,browserSessionPersistence,browserPopupRedirectResolver,
  GoogleAuthProvider,onAuthStateChanged,signInWithPopup,signOut} from "firebase/auth";
import type {PublicAuthConfig} from "./auth-config";
export type PublicIdentity = {uid:string;email:string|null;name?:string|null};
export type AccountClient = {
  observe:(next:(user:PublicIdentity|null)=>void,error:(error:unknown)=>void)=>()=>void;
  login:()=>Promise<void>; logout:()=>Promise<void>;
};
let client:AccountClient|undefined;
export function accountClient(config:PublicAuthConfig):AccountClient {
  if(client)return client;
  const app=initializeApp(config,"public-job-tracker");
  const auth=initializeAuth(app,{persistence:browserSessionPersistence,popupRedirectResolver:browserPopupRedirectResolver});
  const provider=new GoogleAuthProvider();
  provider.setCustomParameters({prompt:"select_account"});
  client={
    observe:(next,error)=>onAuthStateChanged(auth,user=>{
      // No access tokens, refresh tokens, provider credentials or profile photo leave this module.
      next(user?{uid:user.uid,email:user.email,name:user.displayName}:null);
    },error),
    login:async()=>{await signInWithPopup(auth,provider);},
    logout:()=>signOut(auth)
  };
  return client;
}
