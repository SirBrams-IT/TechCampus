{% load static %}/* SirBrams Campus service worker */
const VERSION = 'sb-v4';
const STATIC_CACHE = VERSION + '-static';
const PAGE_CACHE = VERSION + '-pages';
const OFFLINE_URL = '/offline/';
const PRECACHE = [
  OFFLINE_URL,
  "{% static 'asset/css/sb-design.css' %}",
  "{% static 'asset/js/sb-ui.js' %}",
  "{% static 'asset/js/sb-pwa.js' %}",
  "{% static 'assets/img/SirBrams_Logo.png' %}",
  "{% static 'asset/css/sb-app.css' %}",
  "{% static 'assets/img/SirBrams_Logo.png' %}"
];
// Never cache: payments, callbacks, auth, admin, API-like endpoints.
const NEVER = [/^\/stk\//, /^\/pay\//, /^\/api\//, /^\/messages/, /^\/payment/, /^\/check-status\//, /^\/mpesa\//, /^\/admin/, /^\/accounts\//, /^\/login/, /^\/logout/, /^\/chatbot\//, /^\/ws\//];

self.addEventListener('install', (e) => {
  e.waitUntil(caches.open(STATIC_CACHE).then((c) => c.addAll(PRECACHE)).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (e) => {
  e.waitUntil(caches.keys().then((keys) => Promise.all(keys.filter((k) => !k.startsWith(VERSION)).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});

self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET') return;
  const url = new URL(req.url);

  // Navigations: network-first, branded offline fallback.
  if (req.mode === 'navigate') {
    if (url.origin === location.origin && NEVER.some((r) => r.test(url.pathname))) {
      e.respondWith(fetch(req).catch(() => caches.match(OFFLINE_URL)));
      return;
    }
    e.respondWith(
      fetch(req).then((res) => {
        if (res.ok && url.origin === location.origin && /^\/(about|services|contact|courses)?\/?$/.test(url.pathname)) {
          const copy = res.clone(); caches.open(PAGE_CACHE).then((c) => c.put(req, copy));
        }
        return res;
      }).catch(() => caches.match(req).then((hit) => hit || caches.match(OFFLINE_URL)))
    );
    return;
  }

  // Same-origin static files: cache-first.
  if (url.origin === location.origin && url.pathname.startsWith('/static/')) {
    e.respondWith(caches.match(req).then((hit) => hit || fetch(req).then((res) => {
      if (res.ok) { const copy = res.clone(); caches.open(STATIC_CACHE).then((c) => c.put(req, copy)); }
      return res;
    })));
    return;
  }

  // Fonts / icon CDNs: stale-while-revalidate.
  if (/fonts\.(googleapis|gstatic)\.com|cdn\.jsdelivr\.net|cdnjs\.cloudflare\.com/.test(url.host)) {
    e.respondWith(caches.open(STATIC_CACHE).then((c) => c.match(req).then((hit) => {
      const net = fetch(req).then((res) => { if (res.ok || res.type === 'opaque') c.put(req, res.clone()); return res; }).catch(() => hit);
      return hit || net;
    })));
  }
});
