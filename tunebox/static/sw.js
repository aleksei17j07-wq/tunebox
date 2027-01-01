const CACHE="tunebox-shell-v1";
const SHELL=["/player","/static/web.html","/static/style.css","/static/web.css","/static/web.js","/static/util.js","/static/spotify.js","/static/icon.svg","/static/manifest.webmanifest","/static/icons/icon-192.png","/static/icons/icon-512.png"];
self.addEventListener("install",e=>e.waitUntil(caches.open(CACHE).then(c=>c.addAll(SHELL)).then(()=>self.skipWaiting())));
self.addEventListener("activate",e=>e.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim())));
self.addEventListener("fetch",e=>{const u=new URL(e.request.url);if(e.request.method!=="GET"||u.origin!==self.location.origin||u.pathname.startsWith("/api/"))return;if(e.request.mode==="navigate"){e.respondWith(fetch(e.request).catch(()=>caches.match("/player")));return;}e.respondWith(caches.match(e.request).then(c=>c||fetch(e.request)));});
