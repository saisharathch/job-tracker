import {useEffect,useRef,useState} from "react";
import {UserRound,ChevronDown,LayoutDashboard,LogOut,X,BriefcaseBusiness,ShieldCheck,Bookmark} from "lucide-react";
import type {PublicAuthConfig} from "./auth-config";
import type {AccountClient,PublicIdentity} from "./auth-client";
import {authError,remember,requested} from "./auth-session";

export function Account({config,identity,onIdentity,onDashboard}:{config:PublicAuthConfig;identity:PublicIdentity|null;onIdentity:(user:PublicIdentity|null)=>void;onDashboard:()=>void}) {
 const [opened,setOpened]=useState(()=>{try{return requested(window.sessionStorage);}catch{return false;}});
 const [modal,setModal]=useState(false);
 const [menu,setMenu]=useState(false);
 const [attempt,setAttempt]=useState(0);
 const [ready,setReady]=useState(false);
 const [busy,setBusy]=useState(false);
 const [message,setMessage]=useState("");
 const client=useRef<AccountClient|null>(null),running=useRef(false),dialog=useRef<HTMLDialogElement>(null),menuRoot=useRef<HTMLDivElement>(null);
 useEffect(()=>{
  if(!opened)return;
  let active=true;let unsubscribe:(()=>void)|undefined;
  setReady(false);setMessage("");
  void import("./auth-client").then(module=>{
   if(!active)return;
   client.current=module.accountClient(config);
   unsubscribe=client.current.observe(user=>{
    if(!active)return;
    onIdentity(user);setReady(true);
    if(user)setModal(false);
    try{remember(window.sessionStorage,!!user);}catch{/* Storage blocked. */}
   },error=>{if(active){setReady(false);onIdentity(null);setMessage(authError(error));}});
  }).catch(error=>{if(active){setMessage(authError(error));setReady(false);}});
  return ()=>{active=false;unsubscribe?.();client.current=null;};
 },[opened,attempt,config,onIdentity]);
 useEffect(()=>{const el=dialog.current;if(modal&&el&&!el.open)el.showModal();else if(!modal&&el?.open)el.close();},[modal]);
 useEffect(()=>{
  if(!menu)return;
  const outside=(event:PointerEvent)=>{if(event.target instanceof Node&&!menuRoot.current?.contains(event.target))setMenu(false);};
  const escape=(event:KeyboardEvent)=>{if(event.key==="Escape")setMenu(false);};
  document.addEventListener("pointerdown",outside);document.addEventListener("keydown",escape);
  return ()=>{document.removeEventListener("pointerdown",outside);document.removeEventListener("keydown",escape);};
 },[menu]);
 const run=async(action:"login"|"logout")=>{
  if(!client.current||running.current)return;
  running.current=true;setBusy(true);setMessage("");
  try{
   await client.current[action]();
   if(action==="logout"){onIdentity(null);setMenu(false);setOpened(false);setReady(false);try{remember(window.sessionStorage,false);}catch{/* Storage blocked. */}}
  }catch(error){setMessage(authError(error));}
  finally{running.current=false;setBusy(false);}
 };
 const open=()=>{setOpened(true);setModal(true);};
 const name=identity?.name||identity?.email?.split("@")[0]||"My account";
 return <div className="account-nav" aria-label="Public account">
  {identity?<div className="account-menu-wrap" ref={menuRoot}>
   <button className="account-chip" aria-expanded={menu} aria-label="Account menu" onClick={()=>setMenu(v=>!v)}><span className="account-avatar">{name.slice(0,1).toUpperCase()}</span><span className="account-chip-name">{name}</span><ChevronDown size={16}/></button>
   {menu&&<div className="account-menu"><strong>{name}</strong><span className="account-email">{identity.email}</span>
    {config.cloudEnabled&&<button onClick={()=>{setMenu(false);onDashboard();}}><LayoutDashboard size={18}/> My dashboard</button>}
    <button disabled={busy||!ready} onClick={()=>void run("logout")}><LogOut size={18}/> Sign out</button>
    {message&&<span role="status">{message}</span>}
   </div>}
  </div>:<button className="account-signin" onClick={open}><UserRound size={18}/> Sign in <span className="sr-only">with Google</span></button>}
  <dialog ref={dialog} className="login-dialog" aria-labelledby="login-title" onCancel={e=>{e.preventDefault();if(!busy)setModal(false);}} onClose={()=>setModal(false)}>
   <div className="login-visual"><span className="login-brand"><BriefcaseBusiness size={24}/> Job Tracker</span><strong>Make your next move.</strong><p>Explore opportunities and build a career search at your own pace.</p><div className="login-feature"><Bookmark size={20}/><span>{config.cloudEnabled?"Save your opportunities across devices":"Bookmark employers to revisit"}</span></div><div className="login-feature"><ShieldCheck size={20}/><span>Browse freely without an account</span></div></div>
   <div className="login-body"><button className="icon-button dialog-close" aria-label="Close sign-in" disabled={busy} onClick={()=>setModal(false)}><X size={20}/></button>
    <h2 id="login-title">Welcome to Job Tracker</h2><p>Sign in with your Google account to {config.cloudEnabled?"manage your career search":"access your public account"}.</p>
    {ready?<button className="google-button" disabled={busy} onClick={()=>void run("login")}><span className="google-letter" aria-hidden="true">G</span>{busy?"Signing in…":"Continue with Google"}</button>:message?<button className="secondary" onClick={()=>setAttempt(n=>n+1)}>Retry sign-in setup</button>:<p role="status">Preparing secure sign-in…</p>}
    {message&&<p role="status" className="account-error">{message}</p>}
    <button className="text-button guest-link" disabled={busy} onClick={()=>setModal(false)}>Continue as guest</button>
    <small>Authentication is handled by Google and Firebase. We never ask for your Google password.</small>
   </div>
  </dialog>
 </div>;
}
