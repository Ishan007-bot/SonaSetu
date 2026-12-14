// Agent trace (build.md 8: "run -> tool calls with args/results, mode chip"; 8.1: AnimatedList).
// Left: every agent run as a card in React Bits AnimatedList (newest on top, arrow keys work). Right: the chosen
// run's tool calls drawn one by one along a gold rail as they stream in, so the jury watches the agent work.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useMemo, useRef, useState } from "react";
import AnimatedList from "../../components/bits/AnimatedList";
import { Icon } from "../../components/Icon";
import type { AgentMode, AgentRunView, AgentStepView } from "../../lib/api";

export const MODE_STYLE: Record<AgentMode, string> = {
  live: "bg-ok/25 text-[#9be3b6] ring-1 ring-ok/50",
  fallback: "bg-warn/30 text-[#ffcf86] ring-1 ring-warn/60",
  replay: "bg-white/10 text-cream/75 ring-1 ring-white/20",
};
const MODE_LABEL: Record<AgentMode, string> = { live: "Lyzr live", fallback: "Rules (fallback)", replay: "Replay" };
const AGENT: Record<string, string> = { order: "Order Agent", voice_intent: "Voice Intent", wastage_explainer: "Wastage Explainer", slip_reader: "Slip Reader", settlement: "Settlement Agent" };
const TRIGGER: Record<string, string> = {
  "ledger.ISSUE": "Gold issued", "order.created": "Order created", "ledger.RETURN_PIECE": "Piece returned",
  "ledger.RETURN_SCRAP": "Scrap returned", "followup.due": "Follow-up due", "voice.received": "Voice note",
  "voice.typed": "Typed note", "refiner.slip": "Refiner slip", "refiner.lot_confirmed": "Lot confirmed", "settlement.draft": "Settlement drafted",
};
const TOOL_ICON: Record<string, Parameters<typeof Icon>[0]["name"]> = {
  get_order: "doc", get_ledger: "link", get_terms: "doc", get_karigar_load: "user", request_challan: "doc",
  send_message: "phone", schedule_followup: "clock", propose_reassignment: "user", handoff_to_cafe: "store",
  "ocr.paddle": "image", "guard": "shield", "allocation.confirm": "flame", compute_settlement: "rupee",
};

export function ModeChip({ mode, small = false }: { mode: AgentMode | null; small?: boolean }) {
  if (!mode) return <span className={`chip bg-white/10 text-cream/70 ${small ? "px-2 py-0.5 text-xs" : ""}`}>thinking</span>;
  return <span className={`chip ${MODE_STYLE[mode]} ${small ? "px-2 py-0.5 text-xs" : ""}`} data-mode={mode}>{MODE_LABEL[mode]}</span>;
}

function RunCard({ r, selected }: { r: AgentRunView; selected: boolean }) {
  const running = r.status === "running";
  return (
    <div className={`flex w-full min-w-0 flex-col gap-1.5 py-1 ${selected ? "" : "opacity-90"}`} data-testid="run-card">
      <div className="flex items-center gap-2">
        <span className={`size-2.5 shrink-0 rounded-full ${running ? "animate-pulse bg-gold" : r.ok === false ? "bg-bad" : "bg-ok"}`} />
        <span className="truncate font-semibold">{AGENT[r.agent] ?? r.agent}</span>
        {r.order_code && <span className="num shrink-0 rounded-md bg-white/10 px-1.5 text-xs">{r.order_code}</span>}
        <span className="ml-auto shrink-0"><ModeChip mode={r.mode} small /></span>
      </div>
      <div className="flex items-center gap-2 text-xs text-cream/60">
        <span>{TRIGGER[r.trigger] ?? r.trigger}</span>
        <span>·</span>
        <span>{r.steps.length} call{r.steps.length === 1 ? "" : "s"}</span>
        {r.latency_ms != null && !running && <><span>·</span><span className="num">{(r.latency_ms / 1000).toFixed(1)} s</span></>}
        {running && <span className="text-gold">working…</span>}
      </div>
      {r.summary && <p className="line-clamp-2 text-sm leading-snug text-cream/80">{r.summary}</p>}
    </div>
  );
}

function brief(s: AgentStepView): { text: string; tone: "ok" | "bad" | "msg" } {
  const r = s.result ?? {};
  if (r.ok === false) return { text: String(r.error ?? "refused"), tone: "bad" };
  if (s.tool === "send_message") return { text: String(r.text ?? ""), tone: "msg" };
  if (s.tool === "request_challan") return { text: `Challan ${r.number}${r.already_existed ? " (already made at sealing)" : ""}`, tone: "ok" };
  if (s.tool === "schedule_followup") return { text: `Check at ${String(r.due_at ?? "").replace("T", " ").slice(0, 16)} UTC: ${r.purpose ?? ""}`, tone: "ok" };
  if (s.tool === "get_order") return { text: `${r.code}: ${r.status}, due ${r.due_date ?? "—"}, karigar ${(r.karigar as { name?: string })?.name ?? "—"}`, tone: "ok" };
  if (s.tool === "speech.transcribe") return { text: String((r as { text?: string }).text ?? ""), tone: "ok" };
  if (s.tool === "numbers.normalise") {
    const c = (r as { candidates?: { grams: number }[] }).candidates ?? [];
    return { text: c.length ? c.map((x) => `${x.grams} g`).join(", ") : "no weight spoken", tone: "ok" };
  }
  if (s.tool === "guard") return { text: ((r as { corrected?: string[] }).corrected ?? []).join("; "), tone: "bad" };
  const keys = Object.keys(r).filter((k) => k !== "ok").slice(0, 3);
  return { text: keys.map((k) => `${k}: ${JSON.stringify(r[k]).slice(0, 40)}`).join(" · ") || "ok", tone: "ok" };
}

function args(s: AgentStepView): string {
  const a = Object.entries(s.args ?? {}).filter(([k]) => k !== "order_code" && k !== "run_id");
  return a.map(([k, v]) => `${k}=${typeof v === "string" ? v : JSON.stringify(v)}`).join(", ");
}

function Steps({ run }: { run: AgentRunView }) {
  const ref = useRef<HTMLOListElement>(null);
  const shown = useRef(0);
  const count = run.steps.length;
  useGSAP(() => {
    const items = gsap.utils.toArray<HTMLElement>(".step", ref.current);
    const fresh = items.slice(shown.current >= items.length ? 0 : shown.current);
    if (shown.current >= items.length) shown.current = 0;     // a different run was chosen: draw all of it
    gsap.fromTo(fresh, { x: -18, autoAlpha: 0 }, { x: 0, autoAlpha: 1, duration: 0.5, stagger: 0.12, ease: "power3.out" });
    gsap.fromTo(".rail", { scaleY: 0 }, { scaleY: 1, duration: 0.6 + fresh.length * 0.12, ease: "power2.out", transformOrigin: "50% 0%" });
    shown.current = items.length;
  }, { scope: ref, dependencies: [run.run_id, count] });

  if (!count) return <p className="text-cream/60">{run.status === "running" ? "The agent is reading the event…" : "No tool calls."}</p>;
  return (
    <ol ref={ref} className="relative grid grid-cols-[minmax(0,1fr)] gap-3 pl-9" data-testid="run-steps">
      <span className="rail absolute top-2 bottom-2 left-[15px] w-0.5 rounded bg-gradient-to-b from-gold via-gold/60 to-gold/10" aria-hidden />
      {run.steps.map((s, i) => {
        const b = brief(s);
        return (
          <li key={s.step_id ?? i} className="step relative min-w-0" data-tool={s.tool} data-ok={s.ok}>
            <span className={`absolute top-1 -left-9 grid size-8 place-items-center rounded-full ring-4 ring-ink ${s.ok ? "bg-gold text-ink" : "bg-bad text-cream"}`}>
              <Icon name={TOOL_ICON[s.tool] ?? "sparkle"} className="size-4" />
            </span>
            <div className="flex min-w-0 flex-wrap items-center gap-2">
              <code className="rounded-md bg-white/10 px-1.5 py-0.5 text-sm text-gold-soft">{s.tool}</code>
              {s.mode && s.mode !== run.mode && <ModeChip mode={s.mode} small />}
              {args(s) && <span className="min-w-0 truncate text-xs text-cream/55">{args(s)}</span>}
            </div>
            {b.tone === "msg" ? (
              <p className="mt-1.5 rounded-2xl rounded-tl-sm bg-[#1f3b2c] px-3 py-2 text-[15px] leading-snug text-[#e6f6ea]" data-testid="step-message">{b.text}</p>
            ) : (
              <p className={`mt-1 text-sm leading-snug ${b.tone === "bad" ? "text-[#ff9b8f]" : "text-cream/80"}`}>{b.text}</p>
            )}
          </li>
        );
      })}
    </ol>
  );
}

export function Trace({ runs }: { runs: AgentRunView[] }) {
  const [picked, setPicked] = useState<string | null>(null);
  const run = useMemo(() => runs.find((r) => r.run_id === picked) ?? runs[0], [runs, picked]);
  const following = !picked || picked === runs[0]?.run_id;
  const index = Math.max(0, runs.findIndex((r) => r.run_id === run?.run_id));

  return (
    <section className="grid min-w-0 content-start gap-4 rounded-3xl bg-ink/85 p-4 text-cream ring-1 ring-white/10 backdrop-blur lg:p-5" data-testid="trace">
      <header className="flex items-center gap-3">
        <Icon name="sparkle" className="size-5 text-gold" />
        <h2 className="text-xl text-cream">Agent trace</h2>
        <span className="ml-auto text-xs text-cream/55">{following ? "following live" : "paused on a run"}</span>
        {!following && <button className="text-xs font-semibold text-gold underline" onClick={() => setPicked(null)}>Follow live</button>}
      </header>
      {runs.length === 0 ? (
        <p className="text-cream/60">No agent runs yet. Issue gold or create an order and the Order Agent starts here.</p>
      ) : (
        <div className="grid min-w-0 grid-cols-[minmax(0,1fr)] gap-4">
          <AnimatedList
            key={following ? runs[0].run_id : "picked"}
            items={runs.map((r) => ({ id: r.run_id, title: r.run_id }))}
            renderItem={(_item, i) => <RunCard r={runs[i]} selected={i === index} />}
            initialSelectedIndex={index}
            onItemSelect={(_item, i) => setPicked(runs[i].run_id === runs[0].run_id ? null : runs[i].run_id)}
            selectOnHover={false}
            theme="dark"
            accentColor="#D9A441"
            width="100%"
            maxHeight={250}
            animation="slide"
            animateOnce
            frame={false}
            className="min-w-0"
          />
          {run && (
            <div className="min-w-0 rounded-2xl bg-black/25 p-4 ring-1 ring-white/10" data-testid="run-detail" data-run={run.run_id}>
              <div className="mb-3 flex flex-wrap items-center gap-2">
                <span className="font-display text-lg">{AGENT[run.agent] ?? run.agent}</span>
                {run.order_code && <span className="num text-gold-soft">{run.order_code}</span>}
                <span className="text-sm text-cream/60">{TRIGGER[run.trigger] ?? run.trigger}</span>
                <span className="ml-auto"><ModeChip mode={run.mode} /></span>
              </div>
              <Steps run={run} />
              {run.summary && run.status === "done" && (
                <p className="mt-4 border-t border-white/10 pt-3 text-sm text-cream/85" data-testid="run-summary">
                  <span className="label mr-2 text-gold/80">Agent says</span>{run.summary}
                </p>
              )}
            </div>
          )}
        </div>
      )}
    </section>
  );
}
