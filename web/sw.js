// 缓存网页外壳：网络优先，连不上服务时回退到缓存。
// 修改 index.html / style.css / app.js 后请把 VERSION 加一，否则手机上可能继续用旧界面。
const VERSION = 'v2';
const SHELL = ['/', '/style.css', '/app.js', '/manifest.json', '/icons/icon-192.png', '/icons/icon-512.png'];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(VERSION)
      .then((cache) => cache.addAll(SHELL))
      .then(() => self.skipWaiting()));
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== VERSION).map((key) => caches.delete(key))))
      .then(() => self.clients.claim()));
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  const isApp = event.request.method === 'GET' && url.origin === location.origin
    && !url.pathname.startsWith('/api/') && !url.pathname.startsWith('/files/');
  if (!isApp) return;
  event.respondWith(
    fetch(event.request)
      .then((response) => {
        const copy = response.clone();
        caches.open(VERSION).then((cache) => cache.put(event.request, copy));
        return response;
      })
      .catch(() => caches.match(event.request).then((cached) => cached || caches.match('/'))));
});
