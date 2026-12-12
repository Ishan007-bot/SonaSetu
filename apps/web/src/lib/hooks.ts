import { useQuery } from "@tanstack/react-query";
import { useLiveQuery } from "dexie-react-hooks";
import { useEffect, useState, useSyncExternalStore } from "react";
import { api, type Karigar } from "./api";
import { db, type OutboxItem } from "./db";
import { processOutbox, requestBackgroundSync } from "./outbox";

export function useOnline(): boolean {
  return useSyncExternalStore(
    (l) => {
      window.addEventListener("online", l);
      window.addEventListener("offline", l);
      return () => { window.removeEventListener("online", l); window.removeEventListener("offline", l); };
    },
    () => navigator.onLine,
  );
}

export function useOutbox(shopId?: string): OutboxItem[] {
  return useLiveQuery(
    async () => {
      const all = await db.outbox.orderBy("client_created_at").reverse().toArray();
      return shopId ? all.filter((i) => i.shop_id === shopId) : all;
    },
    [shopId],
    [],
  );
}

/** Sync whenever there is a chance: app start, back online, a message from the service
 *  worker, and every 15 s while something is waiting. */
export function useOutboxSync(onSynced?: () => void) {
  const online = useOnline();
  const [syncing, setSyncing] = useState(false);
  const pending = useLiveQuery(() => db.outbox.where("status").anyOf("pending", "syncing").count(), [], 0);

  useEffect(() => {
    let alive = true;
    const go = async () => {
      if (!navigator.onLine) return;
      setSyncing(true);
      const r = await processOutbox().catch(() => null);
      if (alive) setSyncing(false);
      if (r && r.synced > 0) onSynced?.();
    };
    if (online && pending > 0) void go();
    const onMsg = (e: MessageEvent) => { if (e.data?.type === "outbox-synced") onSynced?.(); };
    navigator.serviceWorker?.addEventListener("message", onMsg);
    const t = window.setInterval(() => { if (pending > 0) void go(); }, 15000);
    if (pending > 0) void requestBackgroundSync();
    return () => {
      alive = false;
      window.clearInterval(t);
      navigator.serviceWorker?.removeEventListener("message", onMsg);
    };
  }, [online, pending, onSynced]);

  return { online, pending, syncing };
}

export function useKarigars(shopId: string | undefined) {
  const q = useQuery({ queryKey: ["karigars", shopId], queryFn: () => api.karigars(shopId!), enabled: !!shopId });
  const byId = new Map<string, Karigar>((q.data ?? []).map((k) => [k.id, k]));
  return { ...q, byId };
}

export function cleanName(name: string | null | undefined): string {
  return (name ?? "Unknown").replace(/\s*\(demo\)\s*$/, "");
}
