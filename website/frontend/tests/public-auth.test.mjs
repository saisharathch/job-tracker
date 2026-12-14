import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {publicAuthConfig,authHeaders} from "../public-board/src/auth-config.ts";
import {authError,remember,requested} from "../public-board/src/auth-session.ts";

const env={
 PUBLIC_BOARD_AUTH_ENABLED:"true",PUBLIC_BOARD_FIREBASE_PROJECT_ID:"public-test-project",
 PUBLIC_BOARD_FIREBASE_API_KEY:"AIza"+"0".repeat(35),
 PUBLIC_BOARD_FIREBASE_APP_ID:"1:123456789:web:0123456789abcdef"
};
const headers=readFileSync(new URL("../public-board/public/_headers",import.meta.url),"utf8");
test("disabled auth ignores configuration and retains exact restrictive headers",()=>{
 for(const flag of [undefined,"false","TRUE","1"]){
  assert.equal(publicAuthConfig({...env,PUBLIC_BOARD_AUTH_ENABLED:flag}),null);
 }
 assert.equal(authHeaders(headers,null),headers);
});
test("enabled config derives only the selected Firebase host and rejects malformed inputs",()=>{
 const config=publicAuthConfig({...env,PUBLIC_BOARD_FIREBASE_AUTH_DOMAIN:"malicious.example"});
 assert.equal(config.authDomain,"public-test-project.firebaseapp.com");
 for(const patch of [{PUBLIC_BOARD_FIREBASE_PROJECT_ID:"evil.example"},
  {PUBLIC_BOARD_FIREBASE_API_KEY:"private-secret"},{PUBLIC_BOARD_FIREBASE_APP_ID:""},
  {PUBLIC_BOARD_FIREBASE_PROJECT_ID:"bad; frame-src *"}]){
  assert.throws(()=>publicAuthConfig({...env,...patch}),/configuration/);
 }
 assert.throws(()=>publicAuthConfig({PUBLIC_BOARD_AUTH_ENABLED:"true"}),/configuration/);
});
test("opt-in CSP maintains original protections and limits external origins",()=>{
 const value=authHeaders(headers,publicAuthConfig(env));
 for(const directive of ["object-src 'none'","base-uri 'none'","frame-ancestors 'none'","form-action 'none'",
  "style-src 'self'","img-src 'self' data:","X-Frame-Options: DENY","Cross-Origin-Opener-Policy: same-origin-allow-popups",
  "connect-src 'self' https://identitytoolkit.googleapis.com https://securetoken.googleapis.com",
  "script-src 'self' https://apis.google.com; frame-src https://public-test-project.firebaseapp.com"]){
  assert.ok(value.includes(directive),directive);
 }
 assert.ok(!value.includes("unsafe-inline"));assert.ok(!value.includes("unsafe-eval"));
 assert.throws(()=>authHeaders("wrong",publicAuthConfig(env)),/template/);
});
test("session marker stores no identity or credential and denied storage does not crash",()=>{
 const map=new Map();
 const storage={getItem:k=>map.get(k),setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k)};
 assert.equal(requested(storage),false);remember(storage,true);assert.equal(requested(storage),true);
 assert.deepEqual([...map.values()],["1"]);remember(storage,false);assert.equal(requested(storage),false);
 const denied={getItem(){throw Error("blocked")},setItem(){throw Error("blocked")},removeItem(){throw Error("blocked")}};
 assert.equal(requested(denied),false);assert.doesNotThrow(()=>remember(denied,true));
});
test("provider errors are user-actionable and never expose raw details",()=>{
 assert.match(authError({code:"auth/popup-blocked",message:"SECRET"}),/Allow/);
 assert.match(authError({code:"auth/popup-closed-by-user"}),/cancelled/);
 assert.match(authError({code:"auth/network-request-failed"}),/connection/);
 assert.doesNotMatch(authError({code:"SECRET",message:"SECRET"}),/SECRET/);
});
