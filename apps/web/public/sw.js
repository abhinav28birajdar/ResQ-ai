// Cache only the public application shell. Never cache API responses, evidence or map tiles.
const name = "resq-ui-1";
self.addEventListener("install", (e) =>
  e.waitUntil(
    (async () => {
      const c = await caches.open(name);
      const r = await fetch("/", { cache: "reload" });
      if (!r.ok) return;
      const html = await r.clone().text();
      await c.put("/", r);
      const urls = new Set(
        [...html.matchAll(/(?:src|href)="(\/_next\/static\/[^"]+)"/g)].map(
          (m) => m[1],
        ),
      );
      await Promise.allSettled(
        [...urls, "/mark.svg", "/valley.webp"].map((u) => c.add(u)),
      );
      await self.skipWaiting();
    })(),
  ),
);
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));
self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (
    u.origin !== self.location.origin ||
    e.request.method !== "GET" ||
    e.request.headers.get("rsc")
  )
    return;
  if (u.pathname === "/" && e.request.mode === "navigate")
    e.respondWith(
      fetch(e.request)
        .then(async (r) => {
          if (r.ok) await (await caches.open(name)).put("/", r.clone());
          return r;
        })
        .catch(() => caches.match("/")),
    );
  else if (
    u.pathname.startsWith("/_next/static/") ||
    ["/mark.svg", "/valley.webp"].includes(u.pathname)
  )
    e.respondWith(
      caches.match(e.request).then(
        (r) =>
          r ||
          fetch(e.request).then(async (r) => {
            if (r.ok) await (await caches.open(name)).put(e.request, r.clone());
            return r;
          }),
      ),
    );
});

// Private previews. Page code verifies the opaque reference against the current account.
self.addEventListener("push", (event) => {
  let data;
  try {
    data = event.data?.json()?.data;
  } catch {
    return;
  }
  const kinds = [
    "daily_weather",
    "weekly_weather",
    "tank_check",
    "water_budget",
    "farm_plan",
    "account_update",
  ];
  if (!data || !kinds.includes(data.kind) || !/^[0-9a-f]{64}$/.test(data.ref))
    return;
  const path = data.kind.endsWith("_weather")
    ? "weather"
    : data.kind === "account_update"
      ? "account"
      : "water";
  event.waitUntil(
    (async () => {
      const response = await fetch("/api/v1/routine/" + data.ref + "/observe", {
        method: "POST",
        credentials: "same-origin",
        cache: "no-store",
      });
      if (!response.ok) return;
      const windows = await self.clients.matchAll({
        type: "window",
        includeUncontrolled: true,
      });
      for (const w of windows) w.postMessage({ ref: data.ref });
      await self.registration.showNotification("ResQ AI", {
        body: "A routine update is available.",
        tag: data.ref,
        data: { path },
      });
    })(),
  );
});
self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const path = event.notification.data?.path;
  if (!["weather", "account", "water"].includes(path)) return;
  event.waitUntil(self.clients.openWindow("/#" + path));
});
