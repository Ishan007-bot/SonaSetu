// Small mock screens for each stage of the journey: what the jeweller or karigar actually sees.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useRef } from "react";
import { Icon } from "../../components/Icon";

export function ScaleMock() {
  return (
    <div className="grid gap-4">
      <div className="rounded-2xl bg-[#1f2a1f] p-5 shadow-inner">
        <p className="text-right font-mono text-[clamp(2.4rem,5vw,3.6rem)] tracking-[0.12em] text-[#b6f5a8] [text-shadow:0_0_14px_rgba(160,255,140,.45)]">19.907</p>
        <p className="text-right text-xs text-[#b6f5a8]/60">g · photo 12 Dec, 11:42</p>
      </div>
      <div className="flex flex-wrap gap-2 text-sm">
        <span className="chip bg-ok/10 text-ok"><Icon name="check" className="size-4" /> Reader A 19.907</span>
        <span className="chip bg-ok/10 text-ok"><Icon name="check" className="size-4" /> Reader B 19.907</span>
        <span className="chip bg-ink text-gold"><Icon name="qr" className="size-4" /> Card A-1042 seen</span>
      </div>
    </div>
  );
}

export function VoiceMock() {
  const ref = useRef<HTMLDivElement>(null);
  useGSAP(() => {
    gsap.to(".wv", { scaleY: () => gsap.utils.random(0.25, 1), duration: 0.35, repeat: -1, yoyo: true, repeatRefresh: true, stagger: 0.03, ease: "sine.inOut" });
  }, { scope: ref });
  return (
    <div ref={ref} className="grid gap-3">
      <div className="max-w-[85%] justify-self-end rounded-2xl rounded-br-md bg-[#d9fdd3] p-3 text-ink shadow-sm">
        <div className="flex items-center gap-3">
          <span className="grid size-9 place-items-center rounded-full bg-ok text-white"><Icon name="mic" className="size-4" /></span>
          <span className="flex h-8 items-center gap-[3px]">
            {Array.from({ length: 26 }).map((_, i) => <span key={i} className="wv block h-full w-[3px] origin-center rounded-full bg-ok/70" />)}
          </span>
          <span className="text-xs text-muted">0:06</span>
        </div>
        <p className="mt-2 text-[15px]">উনিশ দশমিক নয় শূন্য সাত, পেয়েছি</p>
        <p className="text-xs text-muted">"Nineteen point nine zero seven, received" · Bengali</p>
      </div>
      <pre className="overflow-x-auto rounded-2xl bg-ink p-3 font-mono text-xs leading-relaxed text-gold-soft">{`{ "intent": "confirm_issue",
  "order": "A-1042",
  "weight_g": 19.907,
  "language": "bn" }`}</pre>
    </div>
  );
}

function Bar({ parts }: { parts: { label: string; g: string; pct: number; color: string }[] }) {
  return (
    <div className="grid gap-3">
      <div className="flex h-5 w-full gap-1 overflow-hidden rounded-full">
        {parts.map((p) => <span key={p.label} className="mb-seg block h-full rounded-full" style={{ width: `${p.pct}%`, background: p.color }} />)}
      </div>
      <ul className="grid gap-1.5 text-sm">
        {parts.map((p) => (
          <li key={p.label} className="flex items-center gap-2"><span className="size-3 rounded-full" style={{ background: p.color }} />
            <span className="flex-1 text-muted">{p.label}</span><span className="num font-semibold">{p.g}</span></li>
        ))}
      </ul>
    </div>
  );
}

export function ReturnMock() {
  return <Bar parts={[
    { label: "Finished piece", g: "16.299 g", pct: 89.4, color: "#D9A441" },
    { label: "Scrap returned", g: "0.751 g", pct: 4.1, color: "#A8761F" },
    { label: "Observed loss (6.5%)", g: "1.185 g", pct: 6.5, color: "#A3332A" },
  ]} />;
}

export function RecoverMock() {
  return (
    <div className="grid gap-4">
      <div className="flex items-center gap-3 rounded-2xl border border-line bg-white p-3 text-sm">
        <Icon name="flame" className="size-6 text-gold-deep" />
        <span className="flex-1"><b>Refiner lot #R-17</b> · sweepings from 9 orders</span>
        <span className="chip bg-gold-soft text-ink">slip read</span>
      </div>
      <Bar parts={[
        { label: "Traced back to A-1042", g: "0.620 g", pct: 52.3, color: "#2F7A4F" },
        { label: "Still unexplained (3.1%)", g: "0.565 g", pct: 47.7, color: "#A3332A" },
      ]} />
    </div>
  );
}

export function SettleMock() {
  return (
    <div className="grid gap-3">
      <div className="flex items-center justify-between rounded-2xl bg-ok/10 p-4 text-ok">
        <span className="font-semibold">3.1% unexplained</span><span className="text-sm">within the agreed 4%</span>
      </div>
      {["Jeweller approved", "Karigar approved (voice note)"].map((t) => (
        <div key={t} className="flex items-center gap-3 rounded-2xl border border-line bg-white p-3">
          <span className="grid size-8 place-items-center rounded-full bg-ink text-gold"><Icon name="check" className="size-4" /></span>{t}
        </div>
      ))}
      <p className="text-sm text-muted">Labour + 5% GST on job-work charges · UPI reference generated (simulated)</p>
    </div>
  );
}
