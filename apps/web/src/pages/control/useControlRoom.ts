// Control Room state: one snapshot, then Server-Sent Events merged in as they arrive (build.md 8, live updates).
// Every event changes the screen at once; a quiet re-read of the snapshot a moment later keeps the KPIs and
// anything the stream does not carry in step.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { control, type AgentRunView, type AgentStepView, type ControlSnapshot } from "../../lib/api";

export type Live = "connecting" | "live" | "lost";
export interface Flash { kind: "step" | "block" | "message" | "tamper" | "restore" | "status"; key: string; at: number }

type Ev = Record<string, unknown>;

function upsertRun(runs: AgentRunView[], patch: Partial<AgentRunView> & { run_id: string }): AgentRunView[] {
  const i = runs.findIndex((r) => r.run_id === patch.run_id);
  if (i === -1) {
    const fresh: AgentRunView = {
      agent: "order", trigger: "", order_code: null, mode: null, status: "running", ok: null, latency_ms: null,
      started_at: new Date().toISOString(), summary: null, steps: [], ...patch,
    };
    return [fresh, ...runs].slice(0, 20);
  }
  const next = runs.slice();
  next[i] = { ...runs[i], ...patch, steps: patch.steps ?? runs[i].steps };
  return next;
}

export function applyEvent(s: ControlSnapshot, topic: string, e: Ev): ControlSnapshot {
  switch (topic) {
    case "agent.run": {
      const patch: Partial<AgentRunView> & { run_id: string } = { run_id: String(e.run_id) };
      for (const k of ["agent", "trigger", "order_code", "mode", "status", "ok", "latency_ms", "summary", "started_at"] as const) {
        if (e[k] !== undefined) (patch as Record<string, unknown>)[k] = e[k];
      }
      return { ...s, runs: upsertRun(s.runs, patch) };
    }
    case "agent.step": {
      if (!e.run_id) return s;
      const step: AgentStepView = {
        step_id: (e.step_id as number) ?? null, tool: String(e.tool), args: (e.args as Record<string, unknown>) ?? {},
        result: (e.result as AgentStepView["result"]) ?? {}, mode: (e.mode as AgentStepView["mode"]) ?? null,
        ok: Boolean(e.ok), at: (e.at as string) ?? null,
      };
      const run = s.runs.find((r) => r.run_id === e.run_id);
      const steps = [...(run?.steps ?? []).filter((x) => x.step_id == null || x.step_id !== step.step_id), step];
      return { ...s, runs: upsertRun(s.runs, { run_id: String(e.run_id), steps }) };
    }
    case "ledger.committed": {
      if (s.chain.some((b) => b.seq === e.seq)) return s;
      const block = {
        seq: Number(e.seq), kind: String(e.kind), gross_g: Number(e.gross_mg) / 1000, fine_g: Number(e.fine_mg) / 1000,
        order_code: (e.order_code as string) ?? null, hash: String(e.hash), prev_hash: String(e.prev_hash),
      };
      return { ...s, chain: [...s.chain, block].slice(-10) };
    }
    case "order.status":
    case "order.created": {
      const code = String(e.code);
      const exists = s.orders.some((o) => o.code === code);
      const orders = exists
        ? s.orders.map((o) => (o.code === code ? { ...o, status: String(e.status) } : o))
        : [...s.orders, { code, status: String(e.status), process: "", design: null, karigar: null, due_date: null }];
      return { ...s, orders };
    }
    case "message.queued":
      return {
        ...s, messages: [{
          id: String(e.id), order_code: (e.order_code as string) ?? null, to: String(e.to), language: String(e.language),
          template: String(e.template), text: String(e.text), voice: Boolean(e.voice), created_at: new Date().toISOString(),
        }, ...s.messages.filter((m) => m.id !== e.id)].slice(0, 8),
      };
    case "chain.tampered":
    case "chain.restored": {
      const v = e.verify as ControlSnapshot["verify"];
      const chain = s.chain.map((b) => (b.seq === e.seq ? { ...b, gross_g: Number(e.gross_mg) / 1000 } : b));
      return { ...s, verify: v ?? s.verify, chain };
    }
    case "mode.changed":
      return { ...s, mode: e.mode as ControlSnapshot["mode"] };
    default:
      return s;
  }
}

const TOPICS = ["agent.run", "agent.step", "ledger.committed", "order.status", "order.created", "message.queued",
  "chain.tampered", "chain.restored", "mode.changed"];

export function useControlRoom(shopId: string | null) {
  const qc = useQueryClient();
  const key = ["control", shopId];
  const snap = useQuery({ queryKey: key, queryFn: () => control.snapshot(shopId!), enabled: !!shopId, refetchInterval: 60_000 });
  const [live, setLive] = useState<Live>("connecting");
  const [flash, setFlash] = useState<Flash | null>(null);
  const settle = useRef<number | undefined>(undefined);

  useEffect(() => {
    if (!shopId || typeof EventSource === "undefined") return;
    const es = new EventSource(control.streamUrl(shopId));
    es.addEventListener("hello", () => setLive("live"));
    es.onerror = () => setLive(es.readyState === EventSource.CLOSED ? "lost" : "connecting");
    const onEvent = (topic: string) => (m: MessageEvent) => {
      let e: Ev;
      try { e = JSON.parse(m.data); } catch { return; }
      setLive("live");
      qc.setQueryData<ControlSnapshot>(["control", shopId], (s) => (s ? applyEvent(s, topic, e) : s));
      const kind: Flash["kind"] | null =
        topic === "agent.step" ? "step" : topic === "ledger.committed" ? "block" : topic === "message.queued" ? "message"
          : topic === "chain.tampered" ? "tamper" : topic === "chain.restored" ? "restore"
            : topic.startsWith("order.") ? "status" : null;
      if (kind) setFlash({ kind, key: String(e.step_id ?? e.seq ?? e.id ?? e.code ?? Date.now()), at: Date.now() });
      // a quiet re-read: KPIs, order codes on new blocks, anything the stream does not carry
      window.clearTimeout(settle.current);
      settle.current = window.setTimeout(() => qc.invalidateQueries({ queryKey: ["control", shopId] }), 1500);
    };
    const handlers = TOPICS.map((t) => [t, onEvent(t)] as const);
    handlers.forEach(([t, h]) => es.addEventListener(t, h as EventListener));
    return () => {
      handlers.forEach(([t, h]) => es.removeEventListener(t, h as EventListener));
      es.close();
      window.clearTimeout(settle.current);
    };
  }, [shopId, qc]);

  return { snap, live, flash };
}
