const CACHE='fihay-frms-v4-security-static';
const STATIC=['/static/style.css','/static/premium.css?v=3','/static/offline.js?v=4','/static/icon/fihay-icon.svg','/manifest.webmanifest'];
self.addEventListener('install',event=>event.waitUntil(caches.open(CACHE).then(c=>c.addAll(STATIC)).then(()=>self.skipWaiting())));
self.addEventListener('activate',event=>event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('fihay-frms-')&&k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener('fetch',event=>{
  if(event.request.method!=='GET')return;
  const url=new URL(event.request.url);
  if(url.origin!==location.origin||!STATIC.includes(url.pathname+url.search))return;
  event.respondWith(fetch(event.request).then(resp=>{
    if(resp.ok){const copy=resp.clone();event.waitUntil(caches.open(CACHE).then(c=>c.put(event.request,copy)));}
    return resp;
  }).catch(()=>caches.match(event.request).then(r=>r||Response.error())));
});
