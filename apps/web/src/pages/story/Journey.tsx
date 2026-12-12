// § 03 How it works: one order's journey. On laptops the section pins; scrolling draws a gold thread
// (DrawSVGPlugin), moves a bead along it (MotionPathPlugin) and rolls the gold figure (React Bits
// Counter) to each stage's value. On phones the stages stack and reveal one by one.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { DrawSVGPlugin } from "gsap/DrawSVGPlugin";
import { MotionPathPlugin } from "gsap/MotionPathPlugin";
import { useRef, useState, type ReactNode } from "react";
import { GoldReadout } from "../../components/GoldReadout";
import { Icon } from "../../components/Icon";
import { useDesktop } from "../../lib/media";
import { RecoverMock, ReturnMock, ScaleMock, SettleMock, VoiceMock } from "./Mocks";
import { Eyebrow } from "./shared";

gsap.registerPlugin(DrawSVGPlugin, MotionPathPlugin);

const STAGES: { key: string; icon: string; title: string; who: string; text: string; mg: number; figure: string; mock: ReactNode }[] = [
  { key: "Issue", icon: "scale", title: "Weigh and seal", who: "Jeweller · app",
    text: "A photo of the scale with the order card beside the pan. Two readers agree on 19.907 g, purity 916 is declared, and 18.235 g of fine gold is sealed into the ledger, even offline.",
    mg: 18235, figure: "fine gold out with the karigar", mock: <ScaleMock /> },
  { key: "Make", icon: "mic", title: "Confirm by voice", who: "Karigar · WhatsApp",
    text: "The karigar replies with a voice note in Bengali. Speech becomes a structured confirmation the agents can act on. No app, no typing.",
    mg: 18235, figure: "confirmed by the karigar", mock: <VoiceMock /> },
  { key: "Return", icon: "sync", title: "Weigh the return", who: "Jeweller · app",
    text: "Piece and scrap are weighed back in. The balance is instant: 1.185 g, or 6.5%, did not come back.",
    mg: 1185, figure: "observed loss · 6.5%", mock: <ReturnMock /> },
  { key: "Recover", icon: "flame", title: "Trace the sweepings", who: "Refiner · slip upload",
    text: "The refiner's lot slip is read and the recovered gold is split back across the orders it came from. 0.620 g belongs to A-1042.",
    mg: 565, figure: "unexplained after recovery · 3.1%", mock: <RecoverMock /> },
  { key: "Settle", icon: "rupee", title: "Settle on evidence", who: "Both sides",
    text: "3.1% is inside the agreed 4% allowance. Both sides approve, labour and GST are computed, and the karigar is paid in days.",
    mg: 565, figure: "settled within the allowance", mock: <SettleMock /> },
];

// a gentle wave through five evenly spaced nodes (viewBox 1000 x 120)
const NODES = [60, 280, 500, 720, 940].map((x, i) => ({ x, y: i % 2 ? 84 : 36 }));
const PATH = NODES.reduce((d, n, i) => {
  if (i === 0) return `M${n.x},${n.y}`;
  const p = NODES[i - 1]; const mx = (p.x + n.x) / 2;
  return `${d} C${mx},${p.y} ${mx},${n.y} ${n.x},${n.y}`;
}, "");

function Pinned() {
  const root = useRef<HTMLElement>(null);
  const [stage, setStage] = useState(0);
  useGSAP(() => {
    const n = STAGES.length;
    gsap.set(".j-thread", { drawSVG: "0%" });
    const tl = gsap.timeline({
      defaults: { ease: "none" },
      scrollTrigger: { trigger: root.current, start: "top top", end: `+=${n * 90}%`, pin: true, scrub: 0.8,
        onUpdate: (st) => setStage(Math.min(n - 1, Math.floor(st.progress * n * 0.999))) },
    });
    tl.to(".j-thread", { drawSVG: "100%", duration: 1 }, 0)
      .to(".j-bead", { duration: 1, motionPath: { path: ".j-path", align: ".j-path", alignOrigin: [0.5, 0.5] } }, 0);
    gsap.utils.toArray<SVGCircleElement>(".j-node").forEach((c, i) =>
      tl.to(c, { attr: { r: 11 }, fill: "#D9A441", duration: 0.04 }, i / (n - 1) - 0.02));
  }, { scope: root });

  const s = STAGES[stage];
  return (
    <section id="journey" ref={root} className="relative flex h-dvh flex-col overflow-hidden bg-ink pt-20 text-cream">
      <div aria-hidden className="pointer-events-none absolute -right-40 top-1/3 size-[36rem] rounded-full bg-gold/10 blur-3xl" />
      <div className="mx-auto w-full max-w-7xl px-10">
        <Eyebrow n="03" dark>How it works</Eyebrow>
        <h2 className="mt-3 text-[clamp(2rem,3.6vw,3.2rem)]">Follow 19.907 g from the counter to the refiner.</h2>
      </div>
      <div className="mx-auto w-full max-w-7xl px-10">
        <svg viewBox="0 0 1000 120" className="mt-6 w-full overflow-visible" aria-hidden>
          <path className="j-path" d={PATH} fill="none" stroke="rgba(241,217,166,.15)" strokeWidth="3" strokeDasharray="2 8" strokeLinecap="round" />
          <path className="j-thread" d={PATH} fill="none" stroke="url(#gold)" strokeWidth="4" strokeLinecap="round" />
          <defs><linearGradient id="gold" x1="0" x2="1"><stop offset="0" stopColor="#A8761F" /><stop offset=".5" stopColor="#F1D9A6" /><stop offset="1" stopColor="#D9A441" /></linearGradient></defs>
          {NODES.map((n, i) => (
            <g key={i}>
              <circle className="j-node" cx={n.x} cy={n.y} r="8" fill="#3a3227" stroke="#D9A441" strokeWidth="2" />
              <text x={n.x} y={n.y + (i % 2 ? 36 : -22)} textAnchor="middle" className="fill-cream/70 text-[15px] font-semibold uppercase tracking-[0.15em]">{STAGES[i].key}</text>
            </g>
          ))}
          <circle className="j-bead" r="9" fill="#F1D9A6" style={{ filter: "drop-shadow(0 0 10px #D9A441)" }} />
        </svg>
      </div>
      <div className="mx-auto grid w-full max-w-7xl flex-1 grid-cols-[1fr_1.1fr] items-center gap-12 px-10 pb-10">
        <div key={s.key} className="animate-[jfade_.5s_var(--ease-gold)]">
          <p className="flex items-center gap-3 text-sm uppercase tracking-[0.18em] text-gold-soft/70">
            <span className="grid size-10 place-items-center rounded-xl bg-gold/15 text-gold"><Icon name={s.icon} /></span>
            0{stage + 1} · {s.who}
          </p>
          <h3 className="mt-4 text-5xl">{s.title}</h3>
          <p className="mt-4 max-w-lg text-lg text-cream/75">{s.text}</p>
          <div className="mt-8">
            <GoldReadout mg={s.mg} size={64} color="#D9A441" />
            <p className="mt-1 text-sm text-cream/55">{s.figure}</p>
          </div>
        </div>
        <div key={`m-${s.key}`} className="animate-[jfade_.6s_var(--ease-gold)] rounded-[1.75rem] bg-cream p-6 text-ink shadow-[0_40px_80px_-40px_rgba(0,0,0,.8)]">
          {s.mock}
        </div>
      </div>
    </section>
  );
}

function Stacked() {
  const root = useRef<HTMLElement>(null);
  useGSAP(() => {
    gsap.utils.toArray<HTMLElement>(".j-card").forEach((c) =>
      gsap.from(c, { y: 50, autoAlpha: 0, duration: 0.8, scrollTrigger: { trigger: c, start: "top 88%", once: true } }));
    gsap.fromTo(".j-rail", { scaleY: 0 }, { scaleY: 1, transformOrigin: "50% 0%", ease: "none",
      scrollTrigger: { trigger: root.current, start: "top 60%", end: "bottom 80%", scrub: true } });
  }, { scope: root });
  return (
    <section id="journey" ref={root} className="relative bg-ink px-5 py-20 text-cream">
      <Eyebrow n="03" dark>How it works</Eyebrow>
      <h2 className="mt-3 text-4xl">Follow 19.907 g from the counter to the refiner.</h2>
      <div className="relative mt-10 grid gap-8 pl-8">
        <span className="j-rail absolute bottom-0 left-[11px] top-0 w-0.5 bg-gradient-to-b from-gold-soft via-gold to-gold-deep" aria-hidden />
        {STAGES.map((s, i) => (
          <article key={s.key} className="j-card relative">
            <span className="absolute -left-8 top-1 grid size-6 place-items-center rounded-full bg-gold text-xs font-bold text-ink">{i + 1}</span>
            <p className="text-sm uppercase tracking-[0.16em] text-gold-soft/70">{s.key} · {s.who}</p>
            <h3 className="mt-1 text-3xl">{s.title}</h3>
            <p className="mt-2 text-cream/75">{s.text}</p>
            <div className="mt-3"><GoldReadout mg={s.mg} size={40} color="#D9A441" /><p className="text-sm text-cream/55">{s.figure}</p></div>
            <div className="mt-4 rounded-3xl bg-cream p-4 text-ink">{s.mock}</div>
          </article>
        ))}
      </div>
    </section>
  );
}

export function Journey() {
  const desktop = useDesktop();
  return desktop ? <Pinned /> : <Stacked />;
}
