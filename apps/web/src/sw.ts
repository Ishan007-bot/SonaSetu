/// <reference lib="webworker" />
// Service worker: app shell offline + background sync of the outbox (build.md section 8).
import { cleanupOutdatedCaches, createHandlerBoundToURL, precacheAndRoute } from "workbox-precaching";
import { NavigationRoute, registerRoute } from "workbox-routing";
import { NetworkFirst } from "workbox-strategies";
import { processOutbox, SYNC_TAG } from "./lib/outbox";

declare const self: ServiceWorkerGlobalScope & { __WB_MANIFEST: Array<{ url: string; revision: string | null }> };

self.skipWaiting();
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));

precacheAndRoute(self.__WB_MANIFEST);
cleanupOutdatedCaches();

// every screen works offline: navigations get the cached app shell
registerRoute(new NavigationRoute(createHandlerBoundToURL("/index.html"), { denylist: [/^\/api\//] }));

// reads (shops, orders, karigars, summaries): fresh when online, last copy when offline
registerRoute(
  ({ url, request }) => request.method === "GET" && url.pathname.startsWith("/api/")
    && !url.pathname.includes("/crop"),
  new NetworkFirst({ cacheName: "api-reads", networkTimeoutSeconds: 4 }),
);

async function syncAndTell() {
  const report = await processOutbox();
  const clients = await self.clients.matchAll({ type: "window" });
  for (const c of clients) c.postMessage({ type: "outbox-synced", report });
  if (report && report.remaining > 0 && !report.offline) throw new Error("retry later");
}

// Background Sync (Chromium): runs even after the tab is closed, once the phone is back online
self.addEventListener("sync", (event: Event) => {
  const e = event as ExtendableEvent & { tag: string };
  if (e.tag === SYNC_TAG) e.waitUntil(syncAndTell());
});

self.addEventListener("message", (event) => {
  if (event.data?.type === "sync-now") event.waitUntil(syncAndTell().catch(() => undefined));
});
