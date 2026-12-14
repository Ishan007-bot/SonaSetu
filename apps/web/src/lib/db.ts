// IndexedDB (Dexie) shared by the page and the service worker.
// Every write goes to the outbox first, with a client UUID (build.md section 8, "Offline").
import Dexie, { type Table } from "dexie";
import type { Box, ReadResult, Assessment } from "./api";

export type OutboxStatus = "pending" | "syncing" | "synced" | "failed";

export interface OutboxItem {
  id: string;                    // client UUID = idempotency key on the server
  kind: "issue" | "return";     // return (M9): the piece below, plus scrap
  shop_id: string;
  order_code: string;
  label: string;                 // "A-1043 · Filigree jhumka pair · Subrata Das", for offline display
  client_created_at: string;     // when the jeweller sealed it on the phone
  reading: string;               // "19.907", as typed or agreed
  gross_mg: number;
  purity_ppt: number;
  fine_mg: number;               // computed on the phone; the server recomputes
  qr_token_seen: string | null;
  photo?: Blob | null;           // kept until the server has it
  box?: Box | null;
  captured_at?: string;
  photo_id?: string | null;      // set once the photo is on the server
  read?: ReadResult | null;      // reader results, when the photo was read
  reading_confirmed?: boolean;
  scrap?: { gross_mg: number; purity_ppt: number; reading: string } | null;   // return only, typed
  status: OutboxStatus;
  attempts: number;
  last_error?: string;
  result?: {
    seq: number; hash: string; prev_hash: string; fine_mg: number; flags: string[]; synced_at: string;
    challan?: { id: string; number: string; date: string } | null;     // Rule 55 challan made on the server (M5)
    assessment?: Assessment;                                           // return only: balance, range, flags (M9)
  };
}

interface Meta { key: string; value: string }

class SonaDB extends Dexie {
  outbox!: Table<OutboxItem, string>;
  meta!: Table<Meta, string>;
  constructor() {
    super("sonasetu");
    this.version(1).stores({ outbox: "id, status, shop_id, order_code, client_created_at", meta: "key" });
  }
}

export const db = new SonaDB();

export async function deviceId(): Promise<string> {
  const row = await db.meta.get("device_id");
  if (row) return row.value;
  const id = `web-${crypto.randomUUID()}`;
  await db.meta.put({ key: "device_id", value: id });
  return id;
}
