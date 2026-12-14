import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {validProfile,validApplication,blankProfile,blankApplication,validBookmark,toggleId,ownedWorkspace,MAX_ITEMS} from "../public-board/src/workspace-model.ts";
import {publicAuthConfig,authHeaders} from "../public-board/src/auth-config.ts";
const env={PUBLIC_BOARD_AUTH_ENABLED:"true",PUBLIC_BOARD_FIREBASE_PROJECT_ID:"public-test-project",PUBLIC_BOARD_FIREBASE_API_KEY:"AIza"+"0".repeat(35),PUBLIC_BOARD_FIREBASE_APP_ID:"1:123456789:web:0123456789abcdef"};
test("workspace requires auth and only cloud opt-in widens CSP",()=>{
 const headers=readFileSync(new URL("../public-board/public/_headers",import.meta.url),"utf8");
 assert.throws(()=>publicAuthConfig({PUBLIC_BOARD_CLOUD_ENABLED:"true"}));
 assert.equal(publicAuthConfig(env).cloudEnabled,false);
 assert.ok(!authHeaders(headers,publicAuthConfig(env)).includes("firestore.googleapis.com"));
 assert.ok(authHeaders(headers,publicAuthConfig({...env,PUBLIC_BOARD_CLOUD_ENABLED:"true"})).includes("https://firestore.googleapis.com"));
});
test("preferences and private application data have fixed bounded fields",()=>{
 assert.ok(validProfile(blankProfile));
 assert.ok(!validProfile({...blankProfile,role:"x".repeat(101)}));
 assert.ok(!validProfile({...blankProfile,admin:true}));
 const a={...blankApplication,company:"Example",title:"Engineer"};
 assert.ok(validApplication(a));
 for(const patch of [{status:"Admin"},{company:" "},{notes:"x".repeat(1001)},{date:"tomorrow"},{id:"extra"}])assert.ok(!validApplication({...a,...patch}));
});
test("bookmarks have bounded URL-safe identifiers and deterministic changes",()=>{
 assert.ok(validBookmark("companies","walmart"));
 assert.ok(!validBookmark("companies","../../private"));
 assert.ok(validBookmark("jobs","a".repeat(32)));
 assert.ok(!validBookmark("jobs","arbitrary"));
 assert.deepEqual(toggleId(["a"],"b",true),["a","b"]);
 assert.deepEqual(toggleId(["a"],"a",true),["a"]);
 assert.deepEqual(toggleId(["a"],"a",false),[]);
 assert.throws(()=>toggleId(Array.from({length:MAX_ITEMS},(_,i)=>String(i)),"new",true));
});
test("different account and guest never receive another account's workspace",()=>{
 const state={uid:"alice",data:{notes:"private"}};
 assert.equal(ownedWorkspace(state,"bob"),null);
 assert.equal(ownedWorkspace(state,undefined),null);
 assert.equal(ownedWorkspace(state,"alice"),state);
});
