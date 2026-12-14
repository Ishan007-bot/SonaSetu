// Control Room "Metrics" tab (build.md 11; M13). Every number comes from ml/eval/results.json through
// GET /api/control-room/metrics (ml/eval/metrics_table.py): nothing is typed by hand. Each card says whether its data
// is synthetic or collected by the team; a target that is missed is shown as missed.
import { useGSAP } from "@gsap/react";
import { useQuery } from "@tanstack/react-query";
import gsap from "gsap";
import { useRef } from "react";
import { Icon } from "../../components/Icon";
import { metrics, type AgentEval, type MetricRow } from "../../lib/api";

const LOOK: Record<MetricRow["status"], [string, string, string]> = {
  pass: ["Meets target", "bg-ok/25 text-[#9be3b6]", "check"],
  fail: ["Below target", "bg-warn/30 text-[#ffcf86]", "alert"],
  not_measured: ["Not measured", "bg-white/10 text-cream/70", "clock"],
};
const SCEN: Record<string, string> = { clean: "Clean", no_reply: "No reply", delay: "Delay", mismatch: "Weight mismatch", ocr_fail: "OCR fail" };

function Card({ r }: { r: MetricRow }) {
  const [label, look, icon] = LOOK[r.status];
  return (
    <article className="metric grid content-start gap-2 rounded-3xl bg-ink/80 p-5 ring-1 ring-white/10 backdrop-blur" data-testid={`metric-${r.key}`} data-status={r.status}>
      <div className="flex items-start justify-between gap-3">
        <h3 className="text-base font-semibold text-cream">{r.metric}</h3>
        <span className={`chip shrink-0 !py-0.5 text-xs ${look}`}><Icon name={icon} className="size-3.5" />{label}</span>
      </div>
      <p className="font-display text-4xl leading-tight text-gold num" data-testid="metric-value">{r.value ?? "–"}</p>
      <p className="text-sm text-cream/60">target {r.target}</p>
      <p className="text-sm text-cream/75">{r.detail}</p>
      <p className="mt-1 flex flex-wrap gap-2 text-xs">
        <span className={`chip !py-0.5 ${r.source === "synthetic" ? "bg-white/10 text-cream/70" : "bg-gold/20 text-gold-soft"}`}>{r.source}</span>
        {r.at && <span className="text-cream/45">measured {new Date(r.at).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}</span>}
      </p>
    </article>
  );
}

function AgentBreakdown({ runs }: { runs: Record<string, AgentEval> }) {
  const order = ["live", "replay", "fallback"].filter((m) => runs[m]);
  if (!order.length) return null;
  return (
    <section className="metric grid gap-4 rounded-3xl bg-ink/80 p-5 ring-1 ring-white/10 backdrop-blur" data-testid="agent-eval">
      <h3 className="font-display text-2xl text-gold-soft">Agent closure by injected failure</h3>
      <div className="grid gap-5 lg:grid-cols-3">
        {order.map((m) => {
          const a = runs[m];
          return (
            <div key={m} className="grid content-start gap-2">
              <p className="text-sm text-cream/70"><b className="text-cream">{m === "live" ? "Lyzr live" : m === "replay" ? "Replay" : "Rules only"}</b> · {a.n} orders · {(100 * a.closure_without_rescue).toFixed(1)}% closed</p>
              {Object.entries(a.by_scenario).map(([k, v]) => (
                <div key={k} className="grid grid-cols-[7.5rem_1fr_3.5rem] items-center gap-2 text-sm">
                  <span className="text-cream/70">{SCEN[k] ?? k}</span>
                  <span className="h-2.5 overflow-hidden rounded-full bg-white/10"><span className="bar block h-full rounded-full bg-gold" style={{ width: `${v.n ? (100 * v.closed) / v.n : 0}%` }} /></span>
                  <span className="text-right font-mono text-cream/80">{v.closed}/{v.n}</span>
                </div>
              ))}
              <p className="text-xs text-cream/50">median {a.median_tool_calls_per_order} tool calls · {a.agent_runs_per_order} agent runs per order{a.p95_agent_latency_ms ? ` · p95 ${(a.p95_agent_latency_ms / 1000).toFixed(1)} s per run` : ""}</p>
              {Object.keys(a.failed_checks).length > 0 && (
                <p className="text-xs text-[#ffcf86]">missed: {Object.entries(a.failed_checks).map(([k, n]) => `${k.replace(/_/g, " ")} ×${n}`).join(", ")}</p>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}

export function Metrics() {
  const q = useQuery({ queryKey: ["metrics"], queryFn: metrics.get, refetchInterval: 60_000 });
  const root = useRef<HTMLDivElement>(null);
  useGSAP(() => {
    if (!q.data) return;
    gsap.from(".metric", { y: 24, autoAlpha: 0, stagger: 0.06, duration: 0.6, ease: "power3.out" });
    gsap.from(".bar", { width: 0, duration: 1.1, ease: "power2.out", stagger: 0.03, delay: 0.3 });
  }, { scope: root, dependencies: [!!q.data] });
  if (q.isLoading) return <p className="p-6 text-cream/60">Loading metrics…</p>;
  if (!q.data) return <p className="p-6 text-[#ffb3aa]">Could not load metrics.</p>;
  const pass = q.data.rows.filter((r) => r.status === "pass").length;
  return (
    <div ref={root} className="grid gap-4" data-testid="metrics">
      <p className="metric text-sm text-cream/65">
        {pass} of {q.data.rows.length} targets met. Every number is read from <code className="text-gold-soft">{q.data.source}</code>, written by the evaluation scripts in <code className="text-gold-soft">ml/eval/</code>; nothing is typed by hand.
      </p>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {q.data.rows.map((r) => <Card key={r.key} r={r} />)}
      </div>
      <AgentBreakdown runs={q.data.agent} />
    </div>
  );
}
