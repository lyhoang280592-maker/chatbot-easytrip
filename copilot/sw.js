// Easy Trip & Visa Co-Pilot Studio — Service Worker (PWA)
const CACHE_NAME = 'easytrip-copilot-v4.0';

const CORE_SHELL_URLS = [
    '/copilot/index_ko.html',
    '/copilot/index.html',
    '/copilot/index_en.html',
    '/copilot/workflow_ko.html',
    '/copilot/index.css?v=4.0',
    '/copilot/app.js?v=4.0',
    '/copilot/manifest.json',
    '/copilot/manifest_ko.json',
    '/copilot/manifest_en.json',
    '/copilot/assets/icons/icon-192.png',
    '/copilot/assets/icons/apple-touch-icon.png'
];

self.addEventListener('install', (event) => {
    event.waitUntil(
        caches.open(CACHE_NAME).then((cache) => {
            return Promise.allSettled(
                CORE_SHELL_URLS.map((url) => cache.add(url))
            );
        }).then(() => self.skipWaiting())
    );
});

self.addEventListener('activate', (event) => {
    event.waitUntil(
        caches.keys().then((keys) => {
            return Promise.all(
                keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))
            );
        }).then(() => self.clients.claim())
    );
});

self.addEventListener('fetch', (event) => {
    const req = event.request;
    if (req.method !== 'GET') return;

    const url = new URL(req.url);
    if (url.origin !== self.location.origin) return;

    // Never intercept backend APIs, admin, or webhooks — always network-only
    if (
        url.pathname.startsWith('/api/') ||
        url.pathname.startsWith('/admin/') ||
        url.pathname.startsWith('/webhook')
    ) {
        return;
    }

    // Only cache /copilot/ shell & static assets with network-first + offline cache fallback
    if (!url.pathname.startsWith('/copilot/')) return;

    event.respondWith(
        fetch(req)
            .then((networkRes) => {
                if (networkRes && networkRes.status === 200) {
                    const copy = networkRes.clone();
                    caches.open(CACHE_NAME).then((cache) => cache.put(req, copy));
                }
                return networkRes;
            })
            .catch(() => {
                return caches.match(req).then((cached) => {
                    if (cached) return cached;
                    if (req.mode === 'navigate') {
                        return caches.match('/copilot/index_ko.html') || caches.match('/copilot/index.html');
                    }
                    return new Response('Offline', { status: 503, statusText: 'Offline' });
                });
            })
    );
});
