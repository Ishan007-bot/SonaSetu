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
  karigar_confirmation: { status: "confirmed" | "disputed" | "waiting"; entry_seq: number; at: string | null; method: string | null } | null;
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
export interface ChallanBrief { id: string; number: string; date: string; direction: "out" | "back" }
export interface IssueResult { order_code: string; status: string; entry: LedgerEntry; flags: string[]; duplicate: boolean; challan: ChallanBrief | null }
export interface ComplianceCheck {
  ok: boolean; issues: { field: string; problem: string; rule: string }[];
  reminders: string[]; mode: "live" | "fallback" | "replay"; run_id: string;
  checked_at?: string;
}
export interface Challan extends ChallanBrief {
  shop_id: string; order_id: string; order_code: string; hsn: string | null; description: string | null;
  qty_g: number; value_paise: number; fine_mg: number; ledger_seq: number; missing: string[];
  job_worker: string | null; job_worker_gstin: string | null; pdf_url: string; compliance: ComplianceCheck | null;
}
export interface Party { name: string | null; address: string | null; gstin: string | null; registered: boolean; state_code: string | null; state: string }
export interface ChallanDetail extends Challan {
  payload: {
    number: string; date: string; direction: string; purpose: string; consigner: Party; consignee: Party;
    principal: Party; job_worker: Party; inter_state: boolean; place_of_supply: string | null;
    order: { code: string; design: string | null; process: string; pieces: number | null };
    lines: { hsn: string; description: string; uqc: string; qty_g: string; gross_mg: number; purity_ppt: number; fine_mg: number; value_paise: number }[];
    total_gross_mg: number; total_fine_mg: number; total_value_paise: number; gold_rate_paise_per_g_fine: number;
    tax: { applicable_rate_ppt: number; charged: boolean; note: string };
    original_challan: { number: string; date: string } | null;
    ledger: { seq: number; hash: string; prev_hash: string; url: string };
  };
}
export type Itc04Period = "H1" | "H2" | "FY";
export interface Itc04 {
  period: { fy: string; code: Itc04Period; label: string; start: string; end: string; due: string };
  table4: { headers: string[]; unverified_headers: string[]; rows: string[][] };
  table5a: { headers: string[]; rows: string[][] };
  totals: { sent_gross_mg: number; back_gross_mg: number; challans_out: number; challans_back: number; losses_gross_mg: number };
  still_with_job_workers: string[];
  note: string;
}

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
  challans: (shopId: string, q: { order_code?: string; direction?: string; start?: string; end?: string } = {}) => {
    const p = new URLSearchParams({ shop_id: shopId });
    Object.entries(q).forEach(([k, v]) => v && p.set(k, v));
    return call<Challan[]>(`/api/challans?${p}`);
  },
  checkChallan: (challanId: string) => call<ComplianceCheck>(`/api/challans/${challanId}/check`, json({})),
  challan: (id: string) => call<ChallanDetail>(`/api/challans/${id}`),
  itc04: (shopId: string, fy: string, period: Itc04Period) => call<Itc04>(`/api/itc04?shop_id=${shopId}&fy=${fy}&period=${period}`),
  itc04Url: (shopId: string, fy: string, period: Itc04Period, table: "zip" | "4" | "5a" = "zip") =>
    `/api/itc04/export?shop_id=${shopId}&fy=${fy}&period=${period}&table=${table}`,
  pdfUrl: (id: string, download = false) => `/api/challans/${id}/pdf${download ? "?download=true" : ""}`,
  receiveReturn: (code: string, body: {
    client_uuid: string; client_created_at: string; qr_token_seen: string | null;
    piece: { gross_mg: number; purity_ppt: number; photo_id: string | null };
    scrap: { gross_mg: number; purity_ppt: number } | null;
  }) => call<ReturnResult>(`/api/orders/${encodeURIComponent(code)}/return`, json(body)),
  wastage: (code: string, lang?: string, fresh = false) =>
    call<WastageView>(`/api/orders/${encodeURIComponent(code)}/wastage?${new URLSearchParams({ ...(lang ? { lang } : {}), ...(fresh ? { fresh: "true" } : {}) })}`),
  assessment: (code: string) =>
    call<{ order_code: string; assessment: Assessment }>(`/api/orders/${encodeURIComponent(code)}/wastage?explain=false`),
  timeline: (code: string) => call<{ order_code: string; status: string; items: TimelineItem[] }>(`/api/orders/${encodeURIComponent(code)}/timeline`),
  issue: (code: string, body: {
    client_uuid: string; client_created_at: string; gross_mg: number; purity_ppt: number;
    photo_id: string | null; qr_token_seen: string | null;
  }) => call<IssueResult>(`/api/orders/${encodeURIComponent(code)}/issue`, json(body)),
};

export interface Box { x: number; y: number; w: number; h: number }

// ---- M6 voice
export type VoiceLang = "hi" | "bn" | "kn" | "ta" | "en";
export interface VoiceStatus {
  speech: { engine: string; stt: boolean; tts: boolean; reason: string | null };
  agent: { voice_intent: boolean; lyzr_key: boolean };
  demo_safe_mode: string; replay_recorded: number;
}
export interface NumberCandidate { grams: number; text: string; unit: "g" | "mg" | null; source: "digits" | "words" }
export interface VoiceIntentOut {
  intent: string; order_code: string | null; weight_g: number | null; delay_days: number | null;
  language: VoiceLang; confidence: number; reply_text: string;
  matches_expected: boolean | null; difference_mg: number | null; expected_weight_g: number | null; expected_kind: string | null;
}
export interface VoiceResult {
  id: string; transcript?: string; audio_url: string | null;
  need_transcript?: boolean; reason?: string; seconds?: number;
  stt?: { text: string; lang: string | null; conf: number | null; engine: string; seconds: number } | null;
  run_id?: string; mode?: "live" | "fallback" | "replay"; error?: string | null; latency_ms?: number; agent_ms?: number;
  intent?: VoiceIntentOut; guard?: string[]; candidates?: NumberCandidate[]; delay_days?: number | null;
  language?: VoiceLang; context?: { code: string; expected_weight_g: number | null; design?: string | null }[];
}
export interface VoicePrompt {
  id: string; lang: VoiceLang; situation: string; say: string; roman: string;
  orders: { code: string; expected_weight_g: number }[];
  expected: { intent: string; weight_g?: number; delay_days?: number };
}

export const voice = {
  status: () => call<VoiceStatus>("/api/voice/status"),
  prompts: () => call<VoicePrompt[]>("/api/voice/prompts"),
  samples: () => call<{ by_prompt: Record<string, number>; total: number }>("/api/voice/samples"),
  note: (q: { shopId: string; audio?: Blob | null; transcript?: string; lang?: VoiceLang | null; orderCode?: string | null; speaker?: string }) => {
    const f = new FormData();
    f.append("shop_id", q.shopId);
    if (q.audio) f.append("audio", q.audio, "note.webm");
    if (q.transcript) f.append("transcript", q.transcript);
    if (q.lang) f.append("lang", q.lang);
    if (q.orderCode) f.append("order_code", q.orderCode);
    f.append("speaker", q.speaker ?? "karigar");
    return call<VoiceResult>("/api/voice/notes", { method: "POST", body: f });
  },
  sample: (promptId: string, audio: Blob) => {
    const f = new FormData();
    f.append("prompt_id", promptId);
    f.append("audio", audio, "sample.webm");
    f.append("consent", "true");
    return call<{ file: string; seconds: number; collected: Record<string, number> }>("/api/voice/samples", { method: "POST", body: f });
  },
  speak: async (text: string, lang: VoiceLang) => {
    const res = await fetch("/api/voice/speak", json({ text, lang }));
    if (!res.ok) throw new HttpError(res.status, "no spoken reply");
    return res.blob();
  },
};

// ---------------------------------------------------------------- Control Room (M7)
export type AgentMode = "live" | "fallback" | "replay";
export interface AgentStepView {
  step_id: number | null; tool: string; args: Record<string, unknown>; result: Record<string, unknown> & { ok?: boolean; error?: string };
  mode: AgentMode | null; ok: boolean; at: string | null;
}
export interface AgentRunView {
  run_id: string; agent: string; trigger: string; order_code: string | null; mode: AgentMode | null;
  status: "running" | "done"; ok: boolean | null; latency_ms: number | null; started_at: string | null;
  summary: string | null; steps: AgentStepView[];
}
export interface ChainBlock {
  seq: number; kind: string; gross_g: number; fine_g: number; order_code: string | null; hash: string; prev_hash: string;
}
export interface QueuedMessage {
  id: string; order_code: string | null; to: string; language: string; template: string; text: string; voice: boolean;
  created_at: string | null;
}
export interface ControlSnapshot {
  shop_id: string; mode: "auto" | "fallback" | "replay" | "off";
  lyzr: { key: boolean; agents: Record<string, boolean>; replay_recorded: Record<string, number> };
  kpis: { gold_out_fine_g: number; unexplained_loss_month_g: number; orders_returned_month: number;
          median_days_to_payment: number | null; open_disputes: number };
  runs: AgentRunView[];
  orders: { code: string; status: string; process: string; design: string | null; karigar: string | null; due_date: string | null }[];
  chain: ChainBlock[];
  verify: { ok: boolean; count?: number; broken_at_seq?: number | null };
  messages: QueuedMessage[];
  pending: { followups: number; proposals: number };
}

const admin = (key: string, body: unknown): RequestInit => ({
  method: "POST", headers: { "Content-Type": "application/json", "X-Admin-Key": key }, body: JSON.stringify(body),
});

export const control = {
  snapshot: (shopId: string) => call<ControlSnapshot>(`/api/control-room/snapshot?shop_id=${shopId}`),
  streamUrl: (shopId: string) => `/api/control-room/stream?shop_id=${shopId}`,
  setMode: (key: string, mode: string) => call<{ mode: string }>("/api/control-room/mode", admin(key, { mode })),
  tamper: (key: string, shopId: string, seq: number, deltaMg = 500) =>
    call<{ verify: { ok: boolean; broken_at_seq?: number } }>("/api/control-room/tamper", admin(key, { shop_id: shopId, seq, delta_mg: deltaMg })),
  restore: (key: string, shopId: string, seq: number) =>
    call<{ verify: { ok: boolean } }>("/api/control-room/restore", admin(key, { shop_id: shopId, seq })),
};

// ---------------------------------------------------------------- Karigar simulator (M8, build.md 9.1)
export interface SimMessage {
  id: string; direction: "in" | "out"; to: string | null; template: string | null; text: string;
  transcript: string | null; language: string | null; voice: boolean; heard_by: string | null; status: string | null;
  order_code: string | null; has_audio: boolean; awaits: "confirm_entry" | "confirm_dispute" | null;
  created_at: string | null; delivered_at: string | null;
}
export interface SimWaiting { await: "confirm_entry" | "confirm_dispute"; order_code: string | null }
export interface SimKarigar {
  id: string; name: string | null; languages: string[]; skills: string[]; waiting: SimWaiting | null; unread: number;
}
export interface SimThread {
  karigar: { id: string; name: string | null; languages: string[]; language: string };
  speech: { engine: string; stt: boolean; tts: boolean; reason: string | null };
  waiting: SimWaiting | null;
  messages: SimMessage[];
}
export interface SimSample { id: string; lang: VoiceLang; text: string; say: string }
export interface SimResult {
  need_transcript?: boolean; reason?: string; seconds?: number;
  inbound?: SimMessage; reply?: SimMessage; mode?: AgentMode; run_id?: string;
  intent?: VoiceIntentOut & { reply_text?: string };
  confirmation?: { id: string; status: "confirmed" | "disputed"; order_code: string | null; entry_seq: number } | null;
  candidates?: NumberCandidate[]; guard?: string[];
}

export const ksim = {
  karigars: (shopId: string) => call<SimKarigar[]>(`/api/karigar-sim/karigars?shop_id=${shopId}`),
  thread: (karigarId: string) => call<SimThread>(`/api/karigar-sim/${karigarId}/thread`),
  samples: () => call<SimSample[]>("/api/karigar-sim/samples"),
  audioUrl: (messageId: string) => `/api/karigar-sim/messages/${messageId}/audio`,
  send: (karigarId: string, q: { text?: string; audio?: Blob | null; deviceTranscript?: string; lang?: string }) => {
    const f = new FormData();
    if (q.text) f.append("text", q.text);
    if (q.audio) f.append("audio", q.audio, "note.webm");
    if (q.deviceTranscript) f.append("device_transcript", q.deviceTranscript);
    if (q.lang) f.append("lang", q.lang);
    return call<SimResult>(`/api/karigar-sim/${karigarId}/inbound`, { method: "POST", body: f });
  },
};

// ---------------------------------------------------------------- Receive return, wastage (M9; build.md 5.3, 5.5)
export type WastageFlag = "outside_usual_range" | "above_allowance";
export interface UsualRange {
  low_ppt: number; typical_ppt: number; high_ppt: number; percentile: number; basis: "fitted" | "process" | "default";
  history: number; since_fit: number; fitted_at: string | null;
}
export interface Assessment {
  balance: Balance; range: UsualRange | null; returned: boolean; allowance_ppt: number | null;
  sweepings_owner: string | null; flags: WastageFlag[];
}
export interface ReturnResult {
  order_code: string; status: string; entries: LedgerEntry[]; flags: string[]; duplicate: boolean;
  challan: ChallanBrief | null; assessment: Assessment;
}
export interface WastageView {
  assessment: Assessment; facts: Record<string, unknown> & { language: string };
  explanation: string | null; next_step: string | null; mode: AgentMode | null; run_id: string | null;
  guard?: string[]; cached?: boolean;
}
export interface TimelineItem {
  at: string; kind: string; title: string; detail: string | null; seq?: number; hash?: string; challan_id?: string;
  language?: string | null; voice?: boolean; mode?: AgentMode | null;
}

// ---- M10 refiner
export interface SlipFields {
  refiner_name: string | null; lot_no: string | null; date: string | null; customer_name: string | null;
  gross_weight_g: number | null; fineness_ppt: number | null; fine_weight_g: number | null;
  period_start: string | null; period_end: string | null;
}
export type SlipField = keyof SlipFields;
export interface SlipProblem { field: SlipField | string; problem: string }
export interface OcrLine { text: string; conf: number; box: [number, number, number, number]; row: number }
export interface RefinerKarigar { id: string; name: string | null; languages: string[] | null; shops: number; orders: number }
export interface SlipRead {
  photo_id: string; image_url: string; size: [number, number]; lines: OcrLine[]; ocr_ms: number;
  fields: SlipFields; source: Record<string, "agent" | "rules" | null>; mode: AgentMode; guard: string[];
  run_id: string; error: string | null; problems: SlipProblem[]; karigar: RefinerKarigar | null;
}
export interface RefinerSample { id: string; title: string; note: string; karigar_id: string; declared_off_platform_mg: number; image_url: string }
export interface LotOrder {
  order_id: string; code: string; process: string; design: string | null; shop_id: string; shop_name: string;
  issued_mg: number; observed_loss_mg: number; share_mg: number; unexplained_before_mg: number; unexplained_after_mg: number;
  wastage_ppt: number; unexplained_before_ppt: number; unexplained_after_ppt: number;
  cap_mg?: number; weight?: number; seq?: number; hash?: string;
}
export interface LotPlan {
  karigar_id: string; karigar_name: string | null; period_start: string; period_end: string;
  recovered_mg: number; declared_off_platform_mg: number; orders: LotOrder[]; shops: { id: string; name: string }[];
  allocated_mg: number; unattributed_mg: number; sums_exact: boolean; problems: SlipProblem[];
}
export interface Lot {
  id: string; lot_no: string; refiner_name: string; karigar_id: string; karigar_name: string | null;
  slip_date: string | null; period_start: string | null; period_end: string | null; gross_mg: number | null;
  fineness_ppt: number | null; recovered_mg: number; declared_off_platform_mg: number; photo_id: string | null;
  orders: LotOrder[]; shops: string[]; allocated_mg: number; unattributed_mg: number; sums_exact: boolean;
  created_at: string | null; synthetic: boolean;
}
export interface LotBody {
  karigar_id: string; period_start: string; period_end: string; fields: SlipFields;
  declared_off_platform_mg: number; photo_id?: string | null; client_uuid?: string; run_id?: string | null;
}
export const refiner = {
  samples: () => call<RefinerSample[]>("/api/refiner/samples"),
  karigars: () => call<RefinerKarigar[]>("/api/refiner/karigars"),
  read: (src: { photo: Blob } | { sample_id: string }) => {
    const f = new FormData();
    if ("photo" in src) f.append("photo", src.photo, "slip.jpg"); else f.append("sample_id", src.sample_id);
    return call<SlipRead>("/api/refiner/slips", { method: "POST", body: f });
  },
  plan: (b: LotBody) => call<LotPlan>("/api/refiner/plan", json(b)),
  confirm: (b: LotBody) => call<Lot>("/api/refiner/lots", json(b)),
  lots: () => call<Lot[]>("/api/refiner/lots"),
};

// ---------------------------------------------------------------- M11 settlement
export interface SettlementLine {
  code: "LABOUR" | "GST_5PCT_ON_JOBWORK" | "WASTAGE_WITHIN_ALLOWANCE_MG" | "EXCESS_LOSS_FOR_DISCUSSION_MG";
  paise?: number; mg?: number; reason_jeweller: string; reason_karigar: string;
}
export interface ApprovalView { decision: "approve" | "reject"; channel: string; at: string | null; transcript: string | null }
export interface SettlementView {
  id: string; order_code: string; order_status: string; process: string; design: string | null;
  shop_id: string | null; shop_name: string | null; karigar: { id: string; name: string | null };
  status: "pending_approval" | "approved" | "paid" | "rejected"; lines: SettlementLine[];
  labour_paise: number; gst_paise: number; total_paise: number; karigar_summary: string | null;
  drafted_by: string | null; run_id: string | null;
  approvals: { jeweller: ApprovalView | null; karigar: ApprovalView | null };
  can_pay: boolean; upi_ref: string | null; simulated: boolean; pay_to: { upi_id: string; link: string } | null; paid_at: string | null; created_at: string | null;
}
export const settlements = {
  forOrder: async (code: string): Promise<SettlementView | null> => {
    try { return await call<SettlementView>(`/api/orders/${code}/settlement`); }
    catch (e) { if (e instanceof HttpError && e.status === 404) return null; throw e; }
  },
  draft: (code: string) => call<SettlementView>(`/api/orders/${code}/settlement`, { method: "POST" }),
  get: (id: string) => call<SettlementView>(`/api/settlements/${id}`),
  list: (shopId: string) => call<SettlementView[]>(`/api/settlements?shop_id=${shopId}`),
  decide: (id: string, decision: "approve" | "reject") => call<SettlementView>(`/api/settlements/${id}/approve`, json({ decision })),
  pay: (id: string, utr?: string) => call<SettlementView>(`/api/settlements/${id}/pay`, json({ utr: utr ?? null })),
  setUpi: (karigarId: string, upi_id: string) => call<{ upi_id: string }>(`/api/karigars/${karigarId}/upi`, { ...json({ upi_id }), method: "PUT" }),
};

// ---------------------------------------------------------------- M12 work passport
export interface PassportSummary {
  orders_completed: number; months_active: number; shops_worked_with: number; on_time_pct: number | null;
  orders_with_due_date: number; process: string | null; median_wastage_pct: string | null; process_median_wastage_pct: string | null;
}
export interface PassportConsentView { share_volume: boolean; share_ontime: boolean; share_wastage: boolean; updated_at: string | null }
export interface PassportCard {
  karigar_id: string; name: string; skills: string[]; synthetic: boolean; summary: PassportSummary;
  consent: PassportConsentView; shares: { token: string; audience: string; expires_at: string; consented: string[] }[];
}
export interface ServedPassport { token: string; payload_text: string; signature: string; alg: string; key_url: string; expired: boolean }
export const passport = {
  card: (k: string) => call<PassportCard>(`/api/passport/${k}`),
  consent: (k: string, c: Partial<PassportConsentView>) => call<PassportConsentView>(`/api/passport/${k}/consent`, { ...json(c), method: "PUT" }),
  share: (k: string, audience: string, days: number) =>
    call<ServedPassport & { verify_path: string; expires_at: string }>(`/api/passport/${k}/share`, json({ audience, days })),
  served: (token: string) => call<ServedPassport>(`/api/verify/${token}`),
  key: () => call<{ alg: string; issuer: string; public_key: string }>("/.well-known/sonasetu-passport-key"),
};

// ---------------------------------------------------------------- M13 metrics (from ml/eval/results.json)
export interface MetricRow {
  key: string; metric: string; target: string; value: string | null; status: "pass" | "fail" | "not_measured";
  source: string; detail: string; at: string | null;
}
export interface AgentEval {
  mode: string; n: number; closure_without_rescue: number; by_scenario: Record<string, { n: number; closed: number }>;
  failed_checks: Record<string, number>; median_tool_calls_per_order: number; agent_runs_per_order: number;
  p95_agent_latency_ms: number | null; at: string;
}
export const metrics = {
  get: () => call<{ rows: MetricRow[]; agent: Record<string, AgentEval>; source: string }>("/api/control-room/metrics"),
};
