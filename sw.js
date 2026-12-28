const CACHE = "trademojo-v1";
const SHELL = [
  "./",
  "./index.html",
  "./css/base.css",
  "./css/dash.css",
  "./js/app.js",
  "./manifest.webmanifest",
  "./assets/favicon.svg",
  "./assets/icons/icon-192.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys().then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))).then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET") return;
  const isApi = /gold-api\.com|standardbullion\.com/.test(url.hostname);
  const isData = url.pathname.endsWith("/data/market.json");
  if (isApi || isData) {
    // Always try the network first so prices and the data file stay fresh; fall back to the last copy offline.
    event.respondWith(
      fetch(event.request).then((res) => {
        const copy = res.clone();
        caches.open(CACHE).then((c) => c.put(isData ? "data/market.json" : event.request, copy));
        return res;
      }).catch(() => caches.match(isData ? "data/market.json" : event.request))
    );
    return;
  }
  event.respondWith(
    fetch(event.request).then((res) => {
      const copy = res.clone();
      caches.open(CACHE).then((c) => c.put(event.request, copy));
      return res;
    }).catch(() => caches.match(event.request).then((r) => r || caches.match("./index.html")))
  );
});
