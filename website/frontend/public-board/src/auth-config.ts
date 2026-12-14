// Firebase web application identifiers are public configuration, not credentials.
export type PublicAuthConfig = {apiKey:string; projectId:string; appId:string; authDomain:string; cloudEnabled?:boolean};
export function publicAuthConfig(env:Record<string,string|undefined>):PublicAuthConfig|null {
  if (env.PUBLIC_BOARD_AUTH_ENABLED !== "true") {
    if(env.PUBLIC_BOARD_CLOUD_ENABLED==="true")throw Error("Public workspace requires authentication");
    return null;
  }
  const {PUBLIC_BOARD_FIREBASE_PROJECT_ID:projectId, PUBLIC_BOARD_FIREBASE_API_KEY:apiKey,
    PUBLIC_BOARD_FIREBASE_APP_ID:appId}=env;
  if (!projectId || !/^[a-z][a-z0-9-]{4,28}[a-z0-9]$/.test(projectId) ||
      !apiKey || !/^AIza[A-Za-z0-9_-]{35}$/.test(apiKey) ||
      !appId || !/^1:[0-9]{5,20}:web:[a-f0-9]{10,64}$/.test(appId))
    throw new Error("Public Google sign-in enabled but Firebase web configuration is incomplete or invalid");
  return {apiKey,projectId,appId,authDomain:projectId+".firebaseapp.com",cloudEnabled:env.PUBLIC_BOARD_CLOUD_ENABLED==="true"};
}
export function authHeaders(original:string,config:PublicAuthConfig|null):string {
  if (!config) return original;
  const connect="connect-src 'self';";
  const script="script-src 'self';";
  if (original.split(connect).length!==2 || original.split(script).length!==2)
    throw new Error("Public security headers template mismatch");
  // Permit only the Firebase sign-in endpoints and this project's auth iframe.
  return original.replace(connect,"connect-src 'self' https://identitytoolkit.googleapis.com https://securetoken.googleapis.com"+(config.cloudEnabled?" https://firestore.googleapis.com":"")+";")
    .replace(script,"script-src 'self' https://apis.google.com; frame-src https://"+config.authDomain+";")
    .replace("  X-Frame-Options: DENY","  Cross-Origin-Opener-Policy: same-origin-allow-popups\n  X-Frame-Options: DENY");
}
