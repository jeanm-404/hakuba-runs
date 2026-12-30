/* Serves the map from this device once the page has saved it there (see "offline" in index.html).
   In the cache, "active" says which copy of each file is in use; the files themselves are kept under a hash of what is in them,
   so a new version can arrive next to the old one and take over in one go. */
const BASE=new URL('./',location.href).href,CDN='https://cdnjs.cloudflare.com/';
let list=null;
const active=()=>list||(list=caches.open('hakuba-map').then(c=>c.match(BASE+'kept/active')).then(r=>r?r.json():null).catch(()=>null).then(j=>{if(!j)list=null;return j;}));
self.addEventListener('install',()=>self.skipWaiting());
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('message',e=>{if(e.data==='saved')list=null;});
self.addEventListener('fetch',e=>{
  const q=e.request,own=q.url.startsWith(BASE);
  if(q.method!=='GET'||!(own||q.url.startsWith(CDN))||q.url.includes('?v='))return;      // "?v=" is the page fetching a new copy
  const u=q.url.split(/[?#]/)[0],k=own?u.slice(BASE.length)||'index.html':u;
  if(k==='offline.json')return;
  e.respondWith(active().then(f=>f&&f[k]?caches.open('hakuba-map').then(c=>c.match(BASE+'kept/'+f[k])):null).catch(()=>null).then(r=>r||fetch(q)));
});
