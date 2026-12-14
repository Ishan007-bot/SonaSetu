// Outbox sync, shared by the page and the service worker (build.md section 8, "Offline").
//
// Each item goes through up to three server calls, and progress is saved after each one, so a
// sync cut off half-way resumes where it stopped:
//   1. photo  -> POST /api/weighins/read      (skipped if it was read while online)
//   2. reading -> POST /api/weighins/photos/{id}/confirm
//   3. entry  -> POST /api/orders/{code}/issue, or /return for a return (idempotent on the client UUID)
// The server hash-chains on arrival; the item shows "pending" until its hash comes back.
import { api, HttpError } from "./api";
import { db, deviceId, type OutboxItem } from "./db";

export const SYNC_TAG = "sonasetu-outbox";

export async function enqueue(item: Omit<OutboxItem, "status" | "attempts">): Promise<void> {
  await db.outbox.put({ ...item, status: "pending", attempts: 0 });
}

export interface SyncReport { synced: number; failed: number; remaining: number; offline: boolean }

async function syncOne(item: OutboxItem): Promise<OutboxItem> {
  let it = { ...item };
  if (!it.photo_id && it.photo) {
    try {
      const r = await api.readScale(it.photo, it.box ?? null, await deviceId(), it.captured_at ?? it.client_created_at);
      it = { ...it, photo_id: r.photo_id, read: r };
    } catch (e) {
      // the gold movement matters more than its photo: after 3 server errors on the photo, seal
      // the entry without it (the server flags it "no_photo") instead of blocking the queue
      if (!(e instanceof HttpError) || e.status < 500 || it.attempts < 3) throw e;
      it = { ...it, photo: null };
    }
    await db.outbox.put(it);
  }
  if (it.photo_id && !it.reading_confirmed) {
    await api.confirmReading(it.photo_id, it.reading);
    it = { ...it, reading_confirmed: true, photo: null };       // the server has the photo now
    await db.outbox.put(it);
  }
  if (it.kind === "return") {
    const res = await api.receiveReturn(it.order_code, {
      client_uuid: it.id, client_created_at: it.client_created_at, qr_token_seen: it.qr_token_seen,
      piece: { gross_mg: it.gross_mg, purity_ppt: it.purity_ppt, photo_id: it.photo_id ?? null },
      scrap: it.scrap ? { gross_mg: it.scrap.gross_mg, purity_ppt: it.scrap.purity_ppt } : null,
    });
    const piece = res.entries.find((e) => e.kind === "RETURN_PIECE") ?? res.entries[res.entries.length - 1];
    return {
      ...it, status: "synced", photo: null, last_error: undefined,
      result: {
        seq: piece.seq, hash: piece.hash, prev_hash: piece.prev_hash, fine_mg: piece.fine_mg, flags: res.flags,
        synced_at: new Date().toISOString(), assessment: res.assessment,
        challan: res.challan ? { id: res.challan.id, number: res.challan.number, date: res.challan.date } : null,
      },
    };
  }
  const res = await api.issue(it.order_code, {
    client_uuid: it.id, client_created_at: it.client_created_at, gross_mg: it.gross_mg,
    purity_ppt: it.purity_ppt, photo_id: it.photo_id ?? null, qr_token_seen: it.qr_token_seen,
  });
  return {
    ...it, status: "synced", photo: null, last_error: undefined,
    result: {
      seq: res.entry.seq, hash: res.entry.hash, prev_hash: res.entry.prev_hash,
      fine_mg: res.entry.fine_mg, flags: res.flags, synced_at: new Date().toISOString(),
      challan: res.challan ? { id: res.challan.id, number: res.challan.number, date: res.challan.date } : null,
    },
  };
}

async function run(): Promise<SyncReport> {
  const report: SyncReport = { synced: 0, failed: 0, remaining: 0, offline: false };
  const queue = await db.outbox.where("status").anyOf("pending", "syncing").sortBy("client_created_at");
  for (const item of queue) {
    await db.outbox.update(item.id, { status: "syncing", attempts: item.attempts + 1 });
    try {
      await db.outbox.put(await syncOne({ ...item, attempts: item.attempts + 1 }));
      report.synced++;
    } catch (e) {
      if (e instanceof HttpError && e.status >= 400 && e.status < 500) {
        // the server understood and refused (e.g. order no longer a draft): needs a person
        await db.outbox.update(item.id, { status: "failed", last_error: e.message });
        report.failed++;
        continue;
      }
      // network down or server error: keep it, in order, and try again later
      await db.outbox.update(item.id, { status: "pending", last_error: e instanceof Error ? e.message : String(e) });
      report.offline = !(e instanceof HttpError);
      break;
    }
  }
  report.remaining = await db.outbox.where("status").anyOf("pending", "syncing").count();
  return report;
}

/** Process the outbox once. A browser-wide lock keeps the page and the service worker from
 *  syncing the same items at the same time (the server would dedupe anyway). */
export async function processOutbox(): Promise<SyncReport | null> {
  const locks = (globalThis.navigator as Navigator | undefined)?.locks;
  if (!locks) return run();
  return locks.request(SYNC_TAG, { ifAvailable: true }, async (lock) => (lock ? run() : null));
}

/** Ask the service worker to sync in the background (Chromium Background Sync). */
export async function requestBackgroundSync(): Promise<boolean> {
  try {
    const reg = await navigator.serviceWorker?.ready;
    const sync = (reg as ServiceWorkerRegistration & { sync?: { register(tag: string): Promise<void> } })?.sync;
    if (!sync) return false;
    await sync.register(SYNC_TAG);
    return true;
  } catch {
    return false;
  }
}

export async function retryFailed(id: string): Promise<void> {
  await db.outbox.update(id, { status: "pending", last_error: undefined });
}

export async function discard(id: string): Promise<void> {
  await db.outbox.delete(id);
}
