/* KOC Union - Service Worker (PWA) — bump CACHE_VERSION on deploy */
const CACHE_VERSION = '2';
const CACHE = 'koc-docs-v' + CACHE_VERSION;
self.addEventListener('install', e => {
  self.skipWaiting();
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(['/', '/assets/app.js', '/assets/styles.css'])));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))));
  self.clients.claim();
});
self.addEventListener('fetch', e => {
  e.respondWith(fetch(e.request).then(r => r).catch(() => caches.match(e.request)));
});
