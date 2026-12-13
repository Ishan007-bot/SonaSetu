// What happened to one voice note, step by step (build.md 6.4, 7.3): heard -> numbers -> agent -> reply.
// A gold rail draws through the four steps as they fill in (GSAP timeline), so the jury sees the agent's
// work rather than a magic answer. The mode chip (live / fallback / replay) is never hidden.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import DecryptedText from "../../components/bits/DecryptedText";
import { GoldReadout } from "../../components/GoldReadout";
import { Icon } from "../../components/Icon";
import { voice, type VoiceResult } from "../../lib/api";
import { useDesktop } from "../../lib/media";

export const INTENT_LABEL: Record<string, string> = {
  confirm_weight: "Confirms the weight", dispute_weight: "Disputes the weight", report_progress: "Reports progress",
  report_delay: "Reports a delay", ask_payment: "Asks about payment", approve_settlement: "Approves the settlement",
  reject_settlement: "Rejects the settlement", declare_offplatform_work: "Mentions other work", other: "Not about an order",
};
const KIND: Record<string, string> = { ISSUE: "issue", RETURN_PIECE: "returned piece", RETURN_SCRAP: "returned scrap" };
export const LANG_NAME: Record<string, string> = { hi: "Hindi", bn: "Bengali", kn: "Kannada", ta: "Tamil", en: "English" };
const MODE = {
  live: { label: "Lyzr agent · live", tone: "bg-ok/15 text-ok", dot: "bg-ok" },
  fallback: { label: "Rule-based fallback", tone: "bg-warn/15 text-warn", dot: "bg-warn" },
  replay: { label: "Replay (demo-safe)", tone: "bg-line text-muted", dot: "bg-muted" },
} as const;

function Step({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <div className="pipe-step relative z-10 min-w-0 rounded-2xl border border-line bg-white p-4 lg:p-5">
      <div className="mb-3 flex items-center gap-2">
        <span className="pipe-dot grid size-7 place-items-center rounded-full bg-ink text-xs font-bold text-gold">{n}</span>
        <p className="label">{title}</p>
      </div>
      {children}
    </div>
  );
}

function ConfidenceRing({ value }: { value: number }) {
  const r = 22, c = 2 * Math.PI * r;
  const ring = useRef<SVGCircleElement>(null);
  useGSAP(() => {
    gsap.fromTo(ring.current, { strokeDashoffset: c }, { strokeDashoffset: c * (1 - value), duration: 1.1, ease: "power3.out", delay: 0.9 });
  }, { dependencies: [value] });
  return (
    <span className="relative grid size-14 shrink-0 place-items-center" role="img" aria-label={`confidence ${Math.round(value * 100)} percent`}>
      <svg viewBox="0 0 56 56" className="absolute inset-0 size-14 -rotate-90" aria-hidden>
        <circle cx="28" cy="28" r={r} fill="none" stroke="currentColor" className="text-line" strokeWidth="5" />
        <circle ref={ring} cx="28" cy="28" r={r} fill="none" stroke="#D9A441" strokeWidth="5" strokeLinecap="round" strokeDasharray={c} strokeDashoffset={c} />
      </svg>
      <span className="num text-sm font-semibold">{Math.round(value * 100)}</span>
    </span>
  );
}

function GramRoll({ grams }: { grams: number }) {
  return <GoldReadout mg={Math.round(grams * 1000)} size={30} className="text-ink" />;
}

export function Pipeline({ r, canSpeak }: { r: VoiceResult; canSpeak: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  const desktop = useDesktop();
  const [playing, setPlaying] = useState(false);
  const i = r.intent!;
  const mode = MODE[r.mode ?? "fallback"];

  useGSAP(() => {
    const tl = gsap.timeline();
    tl.fromTo(".pipe-rail", desktop ? { scaleX: 0 } : { scaleY: 0 }, { scaleX: 1, scaleY: 1, duration: 1.4, ease: "power2.inOut" }, 0)
      .fromTo(".pipe-step", { autoAlpha: 0, y: 18 }, { autoAlpha: 1, y: 0, stagger: 0.28, duration: 0.5, ease: "power3.out" }, 0)
      .fromTo(".pipe-dot", { scale: 0.3 }, { scale: 1, stagger: 0.28, duration: 0.5, ease: "back.out(3)" }, 0.1);
  }, { scope: box, dependencies: [r.run_id, desktop] });

  async function play() {
    setPlaying(true);
    try {
      const blob = await voice.speak(i.reply_text, i.language);
      const a = new Audio(URL.createObjectURL(blob));
      a.onended = () => setPlaying(false);
      await a.play();
    } catch { setPlaying(false); }
  }

  return (
    <div ref={box} className="relative grid grid-cols-1 gap-3 lg:grid-cols-4" data-testid="voice-pipeline" data-intent={i.intent} data-mode={r.mode}>
      <span aria-hidden className={`pipe-rail pointer-events-none absolute z-0 ${desktop ? "left-6 right-6 top-[2.1rem] h-0.5 origin-left" : "bottom-6 left-[1.85rem] top-6 w-0.5 origin-top"} bg-gradient-to-r from-gold-deep via-gold to-gold-soft`} />

      <Step n={1} title="Heard">
        <p className="text-lg leading-snug" data-testid="voice-transcript" lang={r.language}>
          <DecryptedText key={r.run_id} text={r.transcript ?? ""} animateOn="view" sequential speed={14} revealDirection="start" />
        </p>
        <p className="mt-2 text-xs text-muted">
          {r.stt ? <>{r.stt.engine} · {r.stt.seconds}s · {LANG_NAME[r.stt.lang ?? ""] ?? "auto"}</> : "typed"}{" · "}{LANG_NAME[r.language ?? ""]}
        </p>
      </Step>

      <Step n={2} title="Numbers (by code)">
        {r.candidates && r.candidates.length > 0 ? (
          <ul className="grid gap-2">
            {r.candidates.map((c, k) => (
              <li key={k} className="rounded-xl bg-paper px-3 py-2">
                <p className="truncate text-xs text-muted" lang={r.language}>“{c.text}”</p>
                <p className="num font-semibold">{c.grams.toFixed(3)} g</p>
              </li>
            ))}
          </ul>
        ) : <p className="text-muted">No weight spoken.</p>}
        {r.delay_days != null && <p className="mt-2 chip bg-line">{r.delay_days} day{r.delay_days === 1 ? "" : "s"}</p>}
        <p className="mt-2 text-xs text-muted">The agent may only pick from these. It never writes a number.</p>
      </Step>

      <Step n={3} title="Voice Intent Agent">
        <span className={`chip ${mode.tone}`} data-testid="voice-mode"><span className={`mr-1.5 inline-block size-2 rounded-full ${mode.dot}`} />{mode.label}</span>
        <div className="mt-3 flex items-center gap-3">
          <ConfidenceRing value={i.confidence} />
          <div className="min-w-0">
            <p className="font-semibold" data-testid="voice-intent">{INTENT_LABEL[i.intent] ?? i.intent}</p>
            <p className="text-sm text-muted">
              {i.order_code ? <Link to={`/j/orders/${i.order_code}`} className="underline decoration-line underline-offset-4">{i.order_code}</Link> : "no order"}
              {i.delay_days != null && <> · {i.delay_days} days</>}
            </p>
          </div>
        </div>
        {i.weight_g != null && <div className="mt-2"><GramRoll grams={i.weight_g} /></div>}
        <p className="mt-2 text-xs text-muted">{r.agent_ms ?? r.latency_ms} ms{r.error ? ` · ${r.error}` : ""}</p>
        {r.guard && r.guard.length > 0 && <p className="mt-2 rounded-lg bg-warn/10 p-2 text-xs text-warn">Code corrected: {r.guard.join("; ")}</p>}
      </Step>

      <Step n={4} title="Reply to the karigar">
        <p className="font-display text-xl leading-snug" lang={i.language} data-testid="voice-reply">{i.reply_text}</p>
        {i.matches_expected != null && (
          <p className={`mt-3 flex items-start gap-2 rounded-xl px-3 py-2 text-sm font-semibold ${i.matches_expected ? "bg-ok/15 text-ok" : "bg-bad/15 text-bad"}`} data-testid="voice-ledger-check">
            <Icon name={i.matches_expected ? "check" : "alert"} className="mt-0.5 size-4 shrink-0" />
            <span>{i.matches_expected ? `Matches the ledger: ${KIND[i.expected_kind ?? ""] ?? "entry"} ${i.expected_weight_g?.toFixed(3)} g`
              : `Ledger ${KIND[i.expected_kind ?? ""] ?? "entry"} is ${i.expected_weight_g?.toFixed(3)} g (${i.difference_mg! > 0 ? "+" : ""}${i.difference_mg} mg)`}</span>
          </p>
        )}
        {canSpeak ? (
          <button className="btn-ink mt-3 !min-h-[44px] px-4 text-sm" onClick={play} disabled={playing}>
            <Icon name="mic" className="size-4" /> {playing ? "Speaking…" : "Play reply"}
          </button>
        ) : <p className="mt-3 text-xs text-muted">Spoken replies need the Sarvam key; the karigar sees this text.</p>}
      </Step>
    </div>
  );
}
