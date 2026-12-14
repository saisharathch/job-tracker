// Only this opt-in marker is ours; Firebase manages authentication persistence.
const marker="job-tracker-public-auth-requested-v1";
type TabStorage = Pick<Storage,"getItem"|"setItem"|"removeItem">;
export function requested(storage:TabStorage):boolean {
  try{return storage.getItem(marker)==="1";}catch{return false;}
}
export function remember(storage:TabStorage,active:boolean):void {
  try{if(active)storage.setItem(marker,"1");else storage.removeItem(marker);}catch{/* Storage blocked. */}
}
export function authError(error:unknown):string {
  const code=error && typeof error==="object" && "code" in error ? error.code : "";
  if(code==="auth/popup-closed-by-user" || code==="auth/cancelled-popup-request")return "Sign-in cancelled. You can try again.";
  if(code==="auth/popup-blocked")return "Allow the Google sign-in pop-up in your browser and try again.";
  if(code==="auth/network-request-failed")return "Sign-in is temporarily unavailable. Check your connection and try again.";
  return "Account service unavailable. You can continue browsing without signing in.";
}
