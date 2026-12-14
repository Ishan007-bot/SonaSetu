// Where the gold of one order went (build.md 5.3, 5.5; 8.1 motion row "Receive return"):
//  - MassBalanceBar: issued as the full width; piece, scrap, recovered and the rest drawn in by GSAP, to scale
//  - WastageGauge: a dial with the karigar's usual range as a band and the agreed allowance as a tick; the needle
//    swings to the loss with an elastic settle, like a balance coming to rest
//  - Explanation: the Wastage Explainer's words revealed with React Bits ScrollReveal, in the reader's language
// Colours stay neutral: a loss outside the usual range is amber ("look into it"), never red ("someone stole").
import { useGSAP } from "@gsap/react";
import { useQuery } from "@tanstack/react-query";
import gsap from "gsap";
import { DrawSVGPlugin } from "gsap/DrawSVGPlugin";
import { useRef, useState } from "react";
import CountUp from "../../components/bits/CountUp";
import ScrollReveal from "../../components/bits/ScrollReveal";
import { Icon } from "../../components/Icon";
import { api, type Assessment, type Balance, type UsualRange } from "../../lib/api";
import { mgToGrams } from "../../lib/gold";
import type { AgentMode } from "../../lib/api";

/** The agent-mode chip, coloured for light cards (the Control Room's dark-surface version is MODE_STYLE). */
export const MODE_CHIP: Record<AgentMode, string> = {
  live: "bg-ok/12 text-ok ring-1 ring-ok/30",
  fallback: "bg-warn/12 text-warn ring-1 ring-warn/30",
  replay: "bg-line text-muted ring-1 ring-line",
};

gsap.registerPlugin(DrawSVGPlugin);

const SEG = [
  { key: "piece", label: "Finished piece", color: "#D9A441" },
  { key: "scrap", label: "Scrap returned", color: "#A8761F" },
  { key: "recovered", label: "Recovered by refiner", color: "#2F7A4F" },
  { key: "unexplained", label: "Not yet accounted for", color: "#9A5B00" },
] as const;

export function verdict(a: Pick<Assessment, "flags" | "returned">) {
  if (!a.returned) return { tone: "muted", text: "Not returned yet", icon: "clock" };
  if (a.flags.includes("outside_usual_range")) return { tone: "warn", text: "Outside the usual range", icon: "alert" };
  if (a.flags.includes("above_allowance")) return { tone: "gold", text: "Within usual range · above agreed allowance", icon: "doc" };
  return { tone: "ok", text: "Within the usual range", icon: "check" };
}
const TONE: Record<string, string> = {
  warn: "bg-warn/12 text-warn ring-1 ring-warn/30", gold: "bg-gold/15 text-gold-deep ring-1 ring-gold/40",
  ok: "bg-ok/12 text-ok ring-1 ring-ok/30", muted: "bg-line text-muted",
};

export function VerdictChip({ a }: { a: Pick<Assessment, "flags" | "returned"> }) {
  const v = verdict(a);
  return (
    <span className={`chip ${TONE[v.tone]}`} data-testid="verdict" data-flags={a.flags.join(",")}>
      <Icon name={v.icon} className="size-4" />{v.text}
    </span>
  );
}

/** Issued gold as one bar; what came back fills it from the left; the rest is what is not yet accounted for. */
export function MassBalanceBar({ b, preview = false }: { b: Balance; preview?: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  const parts = SEG.map((s) => ({ ...s, mg: Math.max(0, b[s.key as keyof Balance] as number) })).filter((p) => p.mg > 0);
  useGSAP(() => {
    gsap.fromTo(".mb-seg", { scaleX: 0 }, { scaleX: 1, transformOrigin: "0% 50%", duration: 0.9, stagger: 0.22, ease: "expo.out" });
    gsap.fromTo(".mb-row", { autoAlpha: 0, x: -10 }, { autoAlpha: 1, x: 0, duration: 0.5, stagger: 0.12, delay: 0.3 });
  }, { scope: box, dependencies: [b.issued, b.piece, b.scrap, b.recovered] });
  if (b.issued <= 0) return null;
  return (
    <div ref={box} className="grid gap-3" data-testid="mass-balance">
      <div className="flex items-baseline justify-between gap-3">
        <p className="label">{preview ? "If sealed now" : "Where the gold went"}</p>
        <p className="num text-sm text-muted">issued <b className="text-ink">{mgToGrams(b.issued)} g</b> fine</p>
      </div>
      <div className="relative flex h-6 w-full overflow-hidden rounded-full bg-line/60 ring-1 ring-line">
        {parts.map((p) => (
          <span key={p.key} className="mb-seg block h-full first:rounded-l-full last:rounded-r-full"
            style={{ width: `${(p.mg / b.issued) * 100}%`, background: p.key === "unexplained"
              ? `repeating-linear-gradient(135deg, ${p.color} 0 6px, #c98a2a 6px 12px)` : p.color }} />
        ))}
      </div>
      <ul className="grid gap-1.5 text-sm sm:grid-cols-2">
        {parts.map((p) => (
          <li key={p.key} className="mb-row flex items-center gap-2" data-seg={p.key}>
            <span className="size-3 shrink-0 rounded-full" style={{ background: p.color }} />
            <span className="flex-1 text-muted">{p.label}</span>
            <span className="num font-semibold">{mgToGrams(p.mg)} g</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/** A semicircular dial, 0 at the left. Usual range = band; allowance = tick; needle = this order's loss. */
export function WastageGauge({ ppt, range, allowance, flags }: {
  ppt: number; range: UsualRange | null; allowance: number | null; flags: string[];
}) {
  const box = useRef<SVGSVGElement>(null);
  const max = Math.max(60, Math.ceil((Math.max(ppt, range?.high_ppt ?? 0, allowance ?? 0) * 1.35) / 10) * 10);
  const R = 92, C = { x: 110, y: 108 };
  const ang = (v: number) => Math.PI * (1 - Math.min(Math.max(v, 0), max) / max);
  const pt = (v: number, r = R) => ({ x: C.x + r * Math.cos(ang(v)), y: C.y - r * Math.sin(ang(v)) });
  const arc = (a: number, b: number, r = R) => {
    const s = pt(a, r), e = pt(b, r);
    return `M ${s.x} ${s.y} A ${r} ${r} 0 ${b - a > max / 2 ? 1 : 0} 1 ${e.x} ${e.y}`;
  };
  const needleDeg = (v: number) => -90 + (Math.min(Math.max(v, 0), max) / max) * 180;
  const outside = flags.includes("outside_usual_range");
  useGSAP(() => {
    gsap.fromTo(".g-band", { drawSVG: "0%" }, { drawSVG: "100%", duration: 1, ease: "power2.out" });
    gsap.fromTo(".g-needle", { rotation: -90, svgOrigin: `${C.x} ${C.y}` },
      { rotation: needleDeg(ppt), svgOrigin: `${C.x} ${C.y}`, duration: 1.8, ease: "elastic.out(1, 0.45)", delay: 0.35 });
  }, { scope: box, dependencies: [ppt, range?.low_ppt, range?.high_ppt] });
  const pct = (v: number) => (v / 10).toFixed(1);
  return (
    <div className="grid justify-items-center" data-testid="gauge" data-ppt={ppt} data-high={range?.high_ppt ?? ""}>
      <svg ref={box} viewBox="-24 -14 268 142" className="w-full max-w-[22rem]" role="img"
        aria-label={`Loss ${pct(ppt)} percent. Usual range ${range ? `${pct(range.low_ppt)} to ${pct(range.high_ppt)}` : "unknown"} percent.`}>
        <path d={arc(0, max)} stroke="#E4D9C3" strokeWidth="16" fill="none" strokeLinecap="round" />
        {range && <path className="g-band" d={arc(range.low_ppt, range.high_ppt)} stroke="#2F7A4F" strokeOpacity=".55" strokeWidth="16" fill="none" />}
        {range && <path d={arc(range.typical_ppt - max / 400, range.typical_ppt + max / 400)} stroke="#2F7A4F" strokeWidth="16" fill="none" />}
        {allowance != null && (() => { const a = pt(allowance, R - 14), b = pt(allowance, R + 14); return (
          <g><line x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke="#1C1812" strokeWidth="2.5" strokeDasharray="3 2" />
            <text x={pt(allowance, R + 22).x} y={pt(allowance, R + 22).y} fontSize="8" textAnchor="middle" fill="#6B5F4D">allow {pct(allowance)}%</text></g>); })()}
        {[0, max / 2, max].map((v) => (
          <text key={v} x={pt(v, R - 24).x} y={pt(v, R - 24).y + 3} fontSize="8" textAnchor="middle" fill="#6B5F4D">{pct(v)}%</text>
        ))}
        <g className="g-needle">
          <line x1={C.x} y1={C.y} x2={C.x} y2={C.y - R + 6} stroke={outside ? "#9A5B00" : "#1C1812"} strokeWidth="3.5" strokeLinecap="round" />
          <circle cx={C.x} cy={C.y - R + 8} r="4" fill={outside ? "#9A5B00" : "#D9A441"} />
        </g>
        <circle cx={C.x} cy={C.y} r="8" fill="#1C1812" /><circle cx={C.x} cy={C.y} r="3" fill="#D9A441" />
      </svg>
      <p className="-mt-2 font-display text-4xl num"><CountUp to={ppt / 10} from={0} duration={1.6} separator="" decimals={1} />
        <span className="ml-1 text-xl text-muted">% lost</span></p>
      {range && (
        <p className="mt-1 text-center text-sm text-muted">
          usual for this karigar &amp; process: <b className="text-ink">{pct(range.low_ppt)}–{pct(range.high_ppt)}%</b>
          {" "}· typical {pct(range.typical_ppt)}%
          <span className="block text-xs">{range.basis === "fitted" ? `from ${range.history} past returns` : range.basis === "process" ? "no history yet: the process range" : "no fit yet: published ranges"}</span>
        </p>
      )}
    </div>
  );
}

const LANG_LABEL: [string, string][] = [["en", "English"], ["kn", "ಕನ್ನಡ"], ["hi", "हिन्दी"], ["bn", "বাংলা"]];

/** The Wastage Explainer's words (Lyzr, guarded; template if not), in the chosen language. */
export function Explanation({ code, initialLang, version }: { code: string; initialLang?: string; version?: string | number }) {
  const [lang, setLang] = useState(initialLang ?? "en");
  const q = useQuery({ queryKey: ["wastage", code, lang, version], queryFn: () => api.wastage(code, lang), staleTime: 60_000 });
  const pill = useRef<HTMLDivElement>(null);
  useGSAP(() => {
    const on = pill.current?.querySelector<HTMLElement>(`[data-lang="${lang}"]`);
    const bg = pill.current?.querySelector<HTMLElement>(".lang-pill");
    if (on && bg) gsap.to(bg, { x: on.offsetLeft, width: on.offsetWidth, duration: 0.6, ease: "elastic.out(1, 0.7)" });
  }, { scope: pill, dependencies: [lang] });
  const d = q.data;
  return (
    <section className="card grid gap-4 p-5 sm:p-6" data-testid="explanation" data-mode={d?.mode ?? ""}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <span className="grid size-9 place-items-center rounded-xl bg-ink text-gold"><Icon name="sparkle" className="size-5" /></span>
          <p className="font-semibold">Wastage Explainer</p>
          {d?.mode && <span className={`chip !py-0.5 text-xs ${MODE_CHIP[d.mode]}`}>{d.mode === "live" ? "Lyzr live" : d.mode === "fallback" ? "template" : d.mode}</span>}
        </div>
        <div ref={pill} className="relative flex rounded-full bg-paper p-1 text-sm" role="tablist" aria-label="Language">
          <span className="lang-pill absolute inset-y-1 left-0 rounded-full bg-ink" style={{ width: 0 }} />
          {LANG_LABEL.map(([k, label]) => (
            <button key={k} data-lang={k} role="tab" aria-selected={lang === k} onClick={() => setLang(k)}
              className={`relative z-10 rounded-full px-3 py-1 font-semibold transition-colors ${lang === k ? "text-gold" : "text-muted"}`}>{label}</button>
          ))}
        </div>
      </div>
      {q.isLoading || !d ? (
        <div className="grid gap-2" aria-busy>
          {[92, 80, 64].map((w) => <span key={w} className="h-4 animate-pulse rounded bg-line" style={{ width: `${w}%` }} />)}
          <p className="text-xs text-muted">The agent is reading the numbers…</p>
        </div>
      ) : d.explanation ? (
        <>
          <ScrollReveal key={`${lang}-${d.run_id}`} mode="enter" effect="rise" splitBy="words" stagger={0.025} duration={0.6}
            textClassName="!text-[1.1rem] sm:!text-xl !leading-relaxed !font-normal text-ink" containerClassName="!m-0">
            {d.explanation}
          </ScrollReveal>
          <p className="flex gap-3 rounded-2xl bg-paper p-4 text-[15px]" data-testid="next-step" lang={lang}>
            <Icon name="arrow" className="mt-0.5 size-5 shrink-0 text-gold-deep" />
            <span><b className="block text-xs uppercase tracking-wider text-muted">Next step</b>{d.next_step}</span>
          </p>
          {d.guard && d.guard.length > 0 && (
            <p className="text-xs text-muted">The agent's wording was set aside ({d.guard[0]}); this is the checked template.</p>
          )}
        </>
      ) : (
        <p className="text-muted">The explanation appears once the piece is back.</p>
      )}
    </section>
  );
}
