// § 05 languages, § 06 offline and online, § 07 why it matters, closing call to action, footer.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useRef } from "react";
import { Link } from "react-router-dom";
import CountUp from "../../components/bits/CountUp";
import GlareHover from "../../components/bits/GlareHover";
import SpotlightCard from "../../components/bits/SpotlightCard";
import SplitText from "../../components/bits/SplitText";
import StarBorder from "../../components/bits/StarBorder";
import { Mark, Wordmark } from "../../components/AppShell";
import { Icon } from "../../components/Icon";
import { VantaBg } from "../../motion/VantaFog";
import { Eyebrow } from "./shared";

const LANGS = [
  { native: "বাংলা", name: "Bengali", who: "Most karigars in the cluster", say: "উনিশ দশমিক নয় শূন্য সাত" },
  { native: "ಕನ್ನಡ", name: "Kannada", who: "Shop owners and munims", say: "ಹತ್ತೊಂಬತ್ತು ಪಾಯಿಂಟ್ ಒಂಬತ್ತು ಸೊನ್ನೆ ಏಳು" },
  { native: "हिन्दी", name: "Hindi", who: "The common language at the counter", say: "उन्नीस पॉइंट नौ शून्य सात" },
  { native: "English", name: "English, mixed in", who: "How weights are often said", say: "nineteen point nine zero seven" },
];

export function Languages() {
  const root = useRef<HTMLElement>(null);
  useGSAP(() => {
    gsap.from(".lang", { y: 50, autoAlpha: 0, rotate: () => gsap.utils.random(-4, 4), stagger: 0.1, duration: 0.8,
      scrollTrigger: { trigger: ".langs", start: "top 80%", once: true } });
  }, { scope: root });
  return (
    <section id="languages" ref={root} className="bg-paper py-28">
      <div className="mx-auto max-w-7xl px-5 lg:px-10">
        <Eyebrow n="05">For the karigar</Eyebrow>
        <h2 className="mt-4 max-w-3xl text-[clamp(2.2rem,4.4vw,3.8rem)] leading-[1.05]">No app to learn. Just a voice note, in their own language.</h2>
        <p className="mt-4 max-w-2xl text-lg text-muted">The same weight, said four ways. Each one becomes the same confirmed entry: 19.907 g for A-1042.</p>
        <div className="langs mt-12 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {LANGS.map((l) => (
            <SpotlightCard key={l.name} theme="light" spotlightColor="rgba(217,164,65,.35)" intensity={0.3}
              className="lang !rounded-[1.5rem] !border-line !bg-white">
              <div className="flex h-full flex-col gap-3 p-6">
                <p className="font-display text-5xl text-gold-deep">{l.native}</p>
                <p className="font-semibold">{l.name}</p>
                <p className="text-sm text-muted">{l.who}</p>
                <p className="mt-auto rounded-xl bg-cream p-3 text-[15px]">“{l.say}”</p>
              </div>
            </SpotlightCard>
          ))}
        </div>
      </div>
    </section>
  );
}

const MODES = [
  { title: "No internet", icon: "cloud-off", tone: "dark", points: ["Issue gold and photograph the scale", "Order card QR checked on the phone", "Weight typed if needed, flagged for review", "Entry waits safely in the phone's outbox"] },
  { title: "Back online", icon: "sync", tone: "light", points: ["Outbox syncs itself, never twice", "Two scale readers check the photo", "Lyzr agents chase replies and explain wastage", "Entry sealed into the hash chain"] },
];

export function Modes() {
  return (
    <section className="bg-cream py-28">
      <div className="mx-auto max-w-7xl px-5 lg:px-10">
        <Eyebrow n="06">Offline first</Eyebrow>
        <h2 className="mt-4 max-w-3xl text-[clamp(2.2rem,4.4vw,3.8rem)] leading-[1.05]">Built for a shop where the network drops.</h2>
        <div className="mt-12 grid gap-5 lg:grid-cols-2">
          {MODES.map((m) => (
            <GlareHover key={m.title} background={m.tone === "dark" ? "#1C1812" : "#FFFFFF"} borderRadius="28px"
              borderColor={m.tone === "dark" ? "#3a3227" : "#E4D9C3"} glareColor="#F1D9A6" glareOpacity={0.35} width="100%" height="100%">
              <div className={`w-full p-8 ${m.tone === "dark" ? "text-cream" : "text-ink"}`}>
                <span className={`grid size-14 place-items-center rounded-2xl ${m.tone === "dark" ? "bg-gold/15 text-gold" : "bg-ink text-gold"}`}><Icon name={m.icon} className="size-7" /></span>
                <h3 className="mt-5 text-3xl">{m.title}</h3>
                <ul className="mt-5 grid gap-3">
                  {m.points.map((p) => (
                    <li key={p} className="flex gap-3"><Icon name="check" className="mt-1 size-5 shrink-0 text-gold" /><span className={m.tone === "dark" ? "text-cream/80" : "text-muted"}>{p}</span></li>
                  ))}
                </ul>
              </div>
            </GlareHover>
          ))}
        </div>
      </div>
    </section>
  );
}

const STATS = [
  { to: 6.5, dec: 1, suf: "% → 3.1%", text: "unexplained loss on A-1042 once the refiner's recovery is traced back" },
  { to: 2, dec: 0, suf: " readers", text: "must agree on the scale digits before a weight is accepted on its own" },
  { to: 0, dec: 0, suf: " edits", text: "possible to a sealed entry: the database refuses them, the chain exposes them" },
  { to: 0.001, dec: 3, suf: " g", text: "precision: every weight is kept as whole milligrams, never rounded floats" },
];

export function Impact() {
  return (
    <section id="impact" className="bg-ink py-28 text-cream">
      <div className="mx-auto max-w-7xl px-5 lg:px-10">
        <Eyebrow n="07" dark>Why it matters</Eyebrow>
        <h2 className="mt-4 max-w-3xl text-[clamp(2.2rem,4.4vw,3.8rem)] leading-[1.05]">Less gold lost. Disputes settled on evidence. Karigars paid in days.</h2>
        <div className="mt-14 grid gap-px overflow-hidden rounded-[1.75rem] bg-white/10 sm:grid-cols-2 lg:grid-cols-4">
          {STATS.map((s) => (
            <div key={s.text} className="bg-ink p-7">
              <p className="font-display text-5xl text-gold"><CountUp to={s.to} decimals={s.dec} duration={1.6} className="num" /><span className="text-2xl text-gold-soft">{s.suf}</span></p>
              <p className="mt-4 text-cream/70">{s.text}</p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

export function Closing({ appHref }: { appHref: string }) {
  return (
    <VantaBg kind="fog" className="text-cream">
      <div className="mx-auto flex max-w-5xl flex-col items-center px-5 py-32 text-center">
        <SplitText text="Every gram, accounted for." tag="h2" splitType="words" effect="rise" delay={60} duration={0.9}
          className="font-display text-[clamp(2.6rem,6vw,5rem)] font-semibold leading-tight" />
        <p className="mt-2 font-display text-2xl text-gold-soft">সোনা · ಚಿನ್ನ · सोना</p>
        <p className="mt-6 max-w-xl text-lg text-cream/75">Open the jeweller app with demo data. Issue gold, switch the network off, and watch it seal itself when you are back.</p>
        <StarBorder as={Link} to={appHref} color="#F1D9A6" theme="dark" radius={999} thickness={1.5} sparkle
          backgroundColor="#D9A441" textColor="#1C1812" className="mt-10">
          <span className="flex items-center gap-2 px-4 py-1 text-lg font-semibold">Open the jeweller app <Icon name="arrow" /></span>
        </StarBorder>
      </div>
    </VantaBg>
  );
}

export function Footer() {
  const cols = [
    { h: "Product", items: [["Jeweller app", "/login"], ["How it works", "#journey"], ["The ledger", "#ledger"]] },
    { h: "Built with", items: [["Lyzr agents", ""], ["Sarvam speech", ""], ["PaddleOCR + our digit model", ""]] },
    { h: "Team Clarity", items: [["Tech4Bharat 2026 · PS 2.2", ""], ["Bengaluru", ""]] },
  ];
  return (
    <footer className="bg-ink text-cream/70">
      <div className="mx-auto grid max-w-7xl gap-10 px-5 py-16 lg:grid-cols-[1.4fr_1fr_1fr_1fr] lg:px-10">
        <div>
          <div className="flex items-center gap-3"><Mark className="size-10" /><Wordmark size="text-2xl" /></div>
          <p className="mt-3 max-w-xs">A bridge of trust for gold in job-work, between jewellers, karigars and refiners.</p>
        </div>
        {cols.map((c) => (
          <div key={c.h}>
            <p className="text-sm font-semibold uppercase tracking-[0.16em] text-cream">{c.h}</p>
            <ul className="mt-4 grid gap-2">
              {c.items.map(([t, href]) => <li key={t}>{href ? <a href={href} className="hover:text-gold">{t}</a> : t}</li>)}
            </ul>
          </div>
        ))}
      </div>
      <div className="border-t border-white/10">
        <p className="mx-auto max-w-7xl px-5 py-6 text-sm lg:px-10">
          Prototype. All shops, karigars and orders shown are synthetic demo data. SonaSetu explains where gold went; who keeps recovered gold follows the terms both sides agreed.
        </p>
      </div>
    </footer>
  );
}
