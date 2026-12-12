// Typed client for the SonaSetu API. Same-origin: /api is proxied in dev and by Caddy in prod.

export interface Shop { id: string; name: string; address: string | null; language: string | null; synthetic: boolean }
export interface Karigar {
  id: string; name: string | null; languages: string[] | null; skills: string[] | null;
  workshop_address: string | null; synthetic: boolean;
}
export interface Order {
  id: string; code: string; shop_id: string; karigar_id: string; process: string;
  design: string | null; pieces: number | null; occasion_date: string | null; due_date: string | null;
  status: string; qr_token: string; synthetic: boolean; created_at: string | null;
}
export interface Balance {
  issued: number; piece: number; scrap: number; recovered: number;
  observed_loss: number; unexplained: number; wastage_ppt: number; unexplained_ppt: number;
}
export interface OrderDetail extends Order {
  terms: { wastage_allowance_ppt: number; sweepings_owner: string } | null;
  balance: Balance; ledger_entry_count: number;
}
export interface ShopSummary {
  shop_id: string; gold_out_fine_mg: number; orders_by_status: Record<string, number>;
  due_soon: string[]; ledger_entries: number;
}
export interface LedgerEntry {
  id: number; shop_id: string; seq: number; order_id: string | null; kind: string;
  gross_mg: number; purity_ppt: number; fine_mg: number; purity_status: string | null;
  photo_id: string | null; client_created_at: string | null; created_at: string | null;
  prev_hash: string; hash: string; client_uuid: string | null;
}
export interface ReadResult {
  photo_id: string; reading_g: string | null; reader_a: string | null; reader_b: string | null;
  agreed: boolean; confidence: number; needs_manual: boolean; crop_url: string;
}
export interface IssueResult { order_code: string; status: string; entry: LedgerEntry; flags: string[]; duplicate: boolean }

/** A response the server gave (4xx/5xx). Network failures throw TypeError instead. */
export class HttpError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const j = await res.json();
      detail = typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail);
    } catch { /* not json */ }
    throw new HttpError(res.status, detail);
  }
  return res.json() as Promise<T>;
}

const json = (body: unknown): RequestInit => ({
  method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
});

export const api = {
  shops: () => call<Shop[]>("/api/shops"),
  karigars: (shopId: string) => call<Karigar[]>(`/api/shops/${shopId}/karigars`),
  summary: (shopId: string) => call<ShopSummary>(`/api/shops/${shopId}/summary`),
  orders: (shopId: string) => call<Order[]>(`/api/orders?shop_id=${shopId}&limit=200`),
  order: (code: string) => call<OrderDetail>(`/api/orders/${encodeURIComponent(code)}`),
  entries: (shopId: string) => call<LedgerEntry[]>(`/api/ledger/${shopId}/entries`),
  verify: (shopId: string) => call<{ ok: boolean; head?: string; count?: number; broken_at_seq?: number }>(`/api/ledger/${shopId}/verify`),

  readScale: (photo: Blob, box: Box | null, deviceId: string, capturedAt: string) => {
    const f = new FormData();
    f.append("photo", photo, "scale.jpg");
    if (box) {
      f.append("box_x", String(box.x)); f.append("box_y", String(box.y));
      f.append("box_w", String(box.w)); f.append("box_h", String(box.h));
    }
    f.append("device_id", deviceId);
    f.append("captured_at", capturedAt);
    return call<ReadResult>("/api/weighins/read", { method: "POST", body: f });
  },
  confirmReading: (photoId: string, reading: string) =>
    call<{ final_reading_mg: number; manual_override: boolean; flags: string[] }>(
      `/api/weighins/photos/${photoId}/confirm`, json({ reading_g: reading })),
  issue: (code: string, body: {
    client_uuid: string; client_created_at: string; gross_mg: number; purity_ppt: number;
    photo_id: string | null; qr_token_seen: string | null;
  }) => call<IssueResult>(`/api/orders/${encodeURIComponent(code)}/issue`, json(body)),
};

export interface Box { x: number; y: number; w: number; h: number }
