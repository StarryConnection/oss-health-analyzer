import assert from "node:assert/strict";
import test from "node:test";
import {createNativeLibraryMetadata} from "../src/nativeLibraryMetadata.js";
import {emptyLibraryMetadata,updateRepositoryMetadata} from "../src/libraryMetadata.js";

const A = `workspace-${"a".repeat(64)}`;
const B = `workspace-${"b".repeat(64)}`;
const payload = scope => updateRepositoryMetadata(emptyLibraryMetadata(scope),scope,
  "legacy:github:acme/demo",{favorite:true,alias:"样本 {{原样}}"});
function storage() {
  const values = new Map();
  const calls = {get:0,set:0,remove:0};
  return {values,calls,getItem(key){calls.get++;return values.get(key) ?? null;},
    setItem(key,value){calls.set++;values.set(key,value);},removeItem(key){calls.remove++;values.delete(key);}};
}
function deferred() {let resolve;const promise=new Promise(r=>{resolve=r;});return {promise,resolve};}

test("browser metadata persists literal labels in independent workspace scopes",async()=>{
  const store=storage();
  const adapter=createNativeLibraryMetadata({windowObject:null,browserStorage:store});
  assert.equal((await adapter.save(A,payload(A))).status,"saved");
  assert.deepEqual((await adapter.load(A)).metadata,payload(A));
  assert.deepEqual((await adapter.load(B)).metadata,emptyLibraryMetadata(B));
  assert.equal((await adapter.clear(B)).status,"cleared");
  assert.deepEqual((await adapter.load(A)).metadata,payload(A));
  const key=[...store.values.keys()][0];
  store.values.set(key,"{invalid");
  assert.equal((await adapter.load(A)).status,"failed");
  assert.equal(store.values.get(key),"{invalid");
  assert.equal(store.calls.set,1);
});

test("native ready and late bridge selection never leak metadata into browser storage",async()=>{
  const store=storage();const win=new EventTarget();win.chrome={webview:{}};
  const adapter=createNativeLibraryMetadata({windowObject:win,browserStorage:store});
  const pending=adapter.load(A);
  win.pywebview={api:{load_library_metadata:async scope=>({status:"loaded",metadata:payload(scope)}),
    save_library_metadata:async()=>({status:"saved"}),clear_library_metadata:async()=>({status:"cleared"})}};
  win.dispatchEvent(new Event("pywebviewready"));
  assert.deepEqual((await pending).metadata,payload(A));
  assert.equal((await adapter.save(A,payload(A))).status,"saved");
  assert.deepEqual(store.calls,{get:0,set:0,remove:0});
  const lateWin=new EventTarget();
  const late=createNativeLibraryMetadata({windowObject:lateWin,browserStorage:store,bridgeReadyTimeoutMs:1});
  assert.equal((await late.load(A)).status,"loaded");
  lateWin.pywebview=win.pywebview;
  assert.equal((await late.save(A,payload(A))).status,"saved");
  assert.equal(store.calls.set,0);
});

test("a failed or wrong-scope native response stays failed without fallback or private detail",async()=>{
  const store=storage();
  for(const metadata of [payload(B),{...payload(A),private_detail:"secret"}]) {
    const adapter=createNativeLibraryMetadata({browserStorage:store,windowObject:{pywebview:{api:{
      load_library_metadata:async()=>({status:"loaded",metadata}),
      save_library_metadata:async()=>{throw Error("private-path-token");},
      clear_library_metadata:async()=>({status:"failed",message:"private-path-token"})}}}});
    for(const result of [await adapter.load(A),await adapter.save(A,payload(A)),await adapter.clear(A)]) {
      assert.equal(result.status,"failed");assert.doesNotMatch(JSON.stringify(result),/private-path-token/);
    }
  }
  assert.deepEqual(store.calls,{get:0,set:0,remove:0});
});

test("cancelled loads cannot publish late native data and invalid writes never reach the bridge",async()=>{
  const response=deferred();const controller=new AbortController();let writes=0;
  const adapter=createNativeLibraryMetadata({windowObject:{pywebview:{api:{
    load_library_metadata:()=>response.promise,save_library_metadata:async()=>{writes++;return {status:"saved"};}}}}});
  const pending=adapter.load(A,{signal:controller.signal});
  controller.abort();response.resolve({status:"loaded",metadata:payload(A)});
  assert.deepEqual(await pending,{status:"cancelled",workspaceId:A});
  assert.equal((await adapter.save(B,payload(A))).status,"failed");
  assert.equal(writes,0);
});

test("queued native saves freeze caller data and clear preserves invocation order",async()=>{
  const gate=deferred();const started=deferred();const calls=[];
  const adapter=createNativeLibraryMetadata({windowObject:{pywebview:{api:{
    async save_library_metadata(scope,value){calls.push(value.repositories["legacy:github:acme/demo"].alias);
      started.resolve();await gate.promise;return {status:"saved"};},
    async clear_library_metadata(scope){assert.equal(scope,A);calls.push("clear");return {status:"cleared"};}}}}});
  const original=payload(A);const save=adapter.save(A,original);const clear=adapter.clear(A);
  original.repositories["legacy:github:acme/demo"].alias="changed";
  await started.promise;assert.deepEqual(calls,["样本 {{原样}}"]);gate.resolve();
  assert.equal((await save).status,"saved");assert.equal((await clear).status,"cleared");
  assert.deepEqual(calls,["样本 {{原样}}","clear"]);
});
