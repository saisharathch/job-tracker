import {useEffect,useRef,useState} from "react";
import type {PublicAuthConfig} from "./auth-config";
import type {AccountClient,PublicIdentity} from "./auth-client";
import {authError,remember,requested} from "./auth-session";

export function Account({config}:{config:PublicAuthConfig}) {
  const [opened,setOpened]=useState(()=>{try{return requested(window.sessionStorage);}catch{return false;}});
  const [attempt,setAttempt]=useState(0);
  const [ready,setReady]=useState(false);
  const [identity,setIdentity]=useState<PublicIdentity|null>(null);
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState("");
  const client=useRef<AccountClient|null>(null);
  const running=useRef(false);
  useEffect(()=>{
    if(!opened)return;
    let active=true;
    let unsubscribe:(()=>void)|undefined;
    setReady(false);
    setMessage("");
    void import("./auth-client").then(module=>{
      if(!active)return;
      client.current=module.accountClient(config);
      unsubscribe=client.current.observe(user=>{
        if(!active)return;
        setIdentity(user);setReady(true);
        try{remember(window.sessionStorage,!!user);}catch{/* Storage blocked. */}
      },error=>{if(active){setReady(false);setIdentity(null);setMessage(authError(error));}});
    }).catch(error=>{if(active){setMessage(authError(error));setReady(false);}});
    return ()=>{active=false;unsubscribe?.();client.current=null;};
  },[opened,attempt,config]);
  const run=async(action:"login"|"logout")=>{
    if(!client.current||running.current)return;
    running.current=true;setBusy(true);setMessage("");
    try{
      await client.current[action]();
      if(action==="logout"){setIdentity(null);try{remember(window.sessionStorage,false);}catch{/* Storage blocked. */}}
    }catch(error){setMessage(authError(error));}
    finally{running.current=false;setBusy(false);}
  };
  if(!opened)return <section className="account-bar" aria-label="Public account">
    <button className="secondary" onClick={()=>setOpened(true)}>Sign in with Google</button>
    <span>Optional account · browse without signing in</span>
  </section>;
  return <section className="account-bar" aria-label="Public account">
    {identity?<><span className="account-identity">Signed in{identity.email?" as "+identity.email:""}</span>
      <button className="secondary" disabled={busy||!ready} onClick={()=>void run("logout")}>Sign out</button></>:
      ready?<button className="secondary" disabled={busy} onClick={()=>void run("login")}>{busy?"Signing in…":"Continue with Google"}</button>:
      message?<button className="secondary" onClick={()=>setAttempt(n=>n+1)}>Retry sign-in setup</button>:<span role="status">Preparing sign-in…</span>}
    {!identity&&ready&&<button className="text-button" disabled={busy} onClick={()=>{setOpened(false);setReady(false);setMessage("");}}>Continue as guest</button>}
    {message&&<span role="status">{message}</span>}
    <span>Accounts use Google and Firebase. Saved items remain in this browser, not your account.</span>
  </section>;
}
