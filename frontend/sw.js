// VERSION and SHELL are generated from the production build.
const prefix = "hiyori-shell-";
const name = prefix + VERSION;

self.addEventListener("install", event => {
  event.waitUntil(caches.open(name).then(cache =>
    cache.addAll(SHELL.map(path => new Request(path, { cache: "reload" })))
  ));
});

self.addEventListener("activate", event => {
  event.waitUntil((async () => {
    for (const old of await caches.keys()) {
      if (old.startsWith(prefix) && old !== name) await caches.delete(old);
    }
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", event => {
  const url = new URL(event.request.url);
  if (event.request.method !== "GET" || url.origin !== self.location.origin ||
      !SHELL.includes(url.pathname)) return;
  event.respondWith(caches.open(name).then(async cache =>
    await cache.match(url.pathname) || fetch(event.request)
  ));
});
