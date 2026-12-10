type Props={attempt:number;error:string;onRetry:()=>void};

/** A branded connection state, not a CAPTCHA or a claim of verified access. */
export default function ConnectionScreen({attempt,error,onRetry}:Props){
 return <main className="connection-screen">
  <section className={'connection-card'+(error?' is-unavailable':'')} aria-labelledby="connection-title">
   <div className="connection-brand"><img src="/icons/icon.svg" alt="" width="30" height="30"/>Job Tracker</div>
   <div className="connection-symbol" aria-hidden="true">
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
     {error?<><circle cx="12" cy="12" r="9"/><path d="M12 8v5m0 3h.01"/></>:<><rect x="5" y="10" width="14" height="10" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3M12 14v2"/></>}
    </svg>
   </div>
   <h1 id="connection-title">{error?'Unable to connect':'Connecting to Job Tracker'}</h1>
   {error?<><p role="alert">{error}</p><button className="connection-retry" onClick={onRetry}>Try again</button></>:<>
    <p role="status">{attempt>0?'Still connecting. This may take a moment.':'Establishing a secure connection…'}</p>
    <small className="connection-note">Your workspace will open automatically.</small>
   </>}
  </section>
 </main>;
}
