// Network-first navigation. Only a generic public offline message is cached;
// no API responses, credentials, job records, snapshots or application assets.
const CACHE='jt-public-offline-v1';
self.addEventListener('install',event=>{
 event.waitUntil(caches.open(CACHE).then(cache=>cache.add('/offline.html')));
});
self.addEventListener('activate',event=>{
 event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('jt-public-offline-')&&k!==CACHE).map(k=>caches.delete(k)))));
});
self.addEventListener('fetch',event=>{
 const request=event.request,url=new URL(request.url);
 if(request.method!=='GET'||url.origin!==self.location.origin||url.pathname.startsWith('/api/')||request.mode!=='navigate')return;
 event.respondWith(fetch(request).catch(async()=>await caches.match('/offline.html')||new Response('Job Tracker is offline. Reconnect and try again.',{status:503,headers:{'Content-Type':'text/plain'}})));
});
