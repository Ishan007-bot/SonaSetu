// § 01 The problem: four cards stack as you scroll (pinned on laptops), each one step of how gold
// goes missing in job-work today. Figures are the hero order A-1042 (plan.md section 5).
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useRef } from "react";
import CountUp from "../../components/bits/CountUp";
import ScrollReveal from "../../components/bits/ScrollReveal";
import { Eyebrow } from "./shared";

const CARDS = [
  { big: 19.907, dec: 3, unit: "g", title: "handed over on a paper slip", text: "The jeweller weighs 22-carat gold, writes it in a notebook, and the karigar walks out with it. Nothing is photographed or signed." },
  { big: 1.185, dec: 3, unit: "g", title: "missing when the jhumka comes back", text: "Piece and scrap together weigh less than what went out. That is 6.5% of the fine gold, and part of it is normal wastage. Which part?" },
  { big: 0, dec: 0, unit: "proof", title: "of where the gold went", text: "Dust and sweepings from many orders go to one refiner in one lot. The recovered gold comes back as a single number nobody can split by order." },
  { big: 4, dec: 0, unit: "% allowed", title: "wastage, agreed by word of mouth", text: "The allowance is spoken, never recorded or checked. So payment waits on argument, and the karigar, often a migrant worker, carries the risk." },
];

export function Problem() {
  const root = useRef<HTMLElement>(null);
  useGSAP(() => {
    const mm = gsap.matchMedia();
    mm.add("(min-width: 1024px) and (prefers-reduced-motion: no-preference)", () => {
      const cards = gsap.utils.toArray<HTMLElement>(".p-card");
      gsap.set(cards.slice(1), { yPercent: 115, rotate: 3 });
      const tl = gsap.timeline({
        scrollTrigger: { trigger: ".p-stage", start: "top top+=80", end: `+=${cards.length * 70}%`, pin: true, scrub: 0.6,
          onUpdate: (st) => {
            const i = Math.min(cards.length - 1, Math.floor(st.progress * cards.length * 0.999));
            const el = root.current?.querySelector(".p-index");
            if (el) el.textContent = `0${i + 1} / 0${cards.length}`;
          } },
      });
      cards.slice(1).forEach((c, i) => {
        tl.to(c, { yPercent: 0, rotate: 0, ease: "power2.out" }, i)
          .to(cards[i], { scale: 0.92, autoAlpha: 0.35, filter: "blur(2px)", ease: "none" }, i);
      });
    });
    mm.add("(max-width: 1023px)", () => {
      gsap.utils.toArray<HTMLElement>(".p-card").forEach((c) =>
        gsap.from(c, { y: 60, autoAlpha: 0, duration: 0.8, scrollTrigger: { trigger: c, start: "top 88%", once: true } }));
    });
    return () => mm.revert();
  }, { scope: root });

  return (
    <section id="problem" ref={root} className="relative bg-cream py-24">
      <div className="mx-auto max-w-7xl px-5 lg:px-10">
        <Eyebrow n="01">The problem</Eyebrow>
        <ScrollReveal containerClassName="mt-6 max-w-4xl" textClassName="font-display text-[clamp(1.8rem,3.6vw,3.2rem)] leading-tight"
          baseOpacity={0.12} enableBlur blurStrength={6} baseRotation={0} wordAnimationEnd="bottom 60%">
          A jeweller hands a karigar gold for a pair of jhumkas. Weeks later the gold comes back lighter, and nobody can say where the difference went.
        </ScrollReveal>
      </div>
      <div className="p-stage mx-auto mt-14 grid max-w-7xl gap-10 px-5 lg:h-[calc(100dvh-120px)] lg:grid-cols-[1fr_1.3fr] lg:items-center lg:px-10">
        <div className="hidden lg:block">
          <p className="p-index font-display text-7xl text-gold-deep">01 / 04</p>
          <p className="mt-4 max-w-sm text-lg text-muted">One real-shaped order, A-1042, followed from the counter to the refiner. Every number on this page comes from it.</p>
        </div>
        <div className="relative grid gap-5 lg:block lg:h-[22rem]">
          {CARDS.map((c, i) => (
            <article key={i} className="p-card card relative overflow-hidden !bg-white p-8 lg:absolute lg:inset-0" style={{ zIndex: i }}>
              <span className="absolute right-6 top-6 font-display text-sm text-muted lg:hidden">0{i + 1} / 04</span>
              <p className="flex items-baseline gap-3 font-display">
                <CountUp to={c.big} decimals={c.dec} duration={1.4} className="num text-[clamp(3.5rem,7vw,6.5rem)] font-semibold leading-none text-ink" />
                <span className="text-2xl text-gold-deep">{c.unit}</span>
              </p>
              <h3 className="mt-3 text-3xl">{c.title}</h3>
              <p className="mt-4 max-w-xl text-lg text-muted">{c.text}</p>
              <span aria-hidden className="absolute -bottom-20 -right-20 size-64 rounded-full bg-gold/10 blur-2xl" />
            </article>
          ))}
        </div>
      </div>
    </section>
  );
}
