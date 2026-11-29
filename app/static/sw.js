/**
 * ASHA Bol — Offline App-Shell Service Worker
 * - Never intercepts or caches /api/*, /health, or /sw.js (always network).
 * - Uses strict network-first for HTML, JS, CSS, manifest, and icons; serves Cache Storage
 *   entries only as an offline fallback when network fetch fails.
 */

const CACHE_NAME = 'asha-bol-shell-v2';
const APP_SHELL_URLS = [
  '/',
  '/manifest.json',
  '/static/css/style.css',
  '/static/js/app.js',
  '/static/js/speech.js',
  '/static/icons/icon.svg',
  '/static/icons/icon-192.png',
  '/static/icons/icon-512.png',
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(APP_SHELL_URLS))
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  // Never cache or intercept API endpoints, health probes, or the service worker script itself
  if (url.pathname.startsWith('/api/') || url.pathname === '/health' || url.pathname === '/sw.js') {
    return;
  }

  // Network-first for HTML navigations, JS, CSS, manifest, and icons; cache only on offline fallback
  event.respondWith(
    fetch(request)
      .then((response) => {
        if (
          response &&
          response.ok &&
          (url.pathname === '/' ||
            url.pathname === '/manifest.json' ||
            url.pathname.startsWith('/static/'))
        ) {
          const cacheKey = request.mode === 'navigate' ? '/' : request;
          const copy = response.clone();
          caches.open(CACHE_NAME).then((cache) => cache.put(cacheKey, copy));
        }
        return response;
      })
      .catch(() => {
        if (request.mode === 'navigate') {
          return caches.match('/');
        }
        return caches.match(request);
      })
  );
});
