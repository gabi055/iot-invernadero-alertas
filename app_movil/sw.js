const CACHE = "invernadero-v1";
const ARCHIVOS = ["/app/", "/app/index.html", "/app/app.js", "/app/manifest.json", "/app/icon-192.png"];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(ARCHIVOS)));
  self.skipWaiting();
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE).map((k) => caches.delete(k)))));
  self.clients.claim();
});


self.addEventListener("fetch", (e) => {
  if (e.request.method !== "GET" || !e.request.url.includes("/app/")) return;
  e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));
});

self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  e.waitUntil(clients.matchAll({ type: "window" }).then((lista) => {
    for (const c of lista) if ("focus" in c) return c.focus();
    return clients.openWindow("/app/");
  }));
});