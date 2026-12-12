// § 04 The ledger: blocks seal one after another as you scroll, then one entry is quietly edited
// (18.500 g → 19.000 g) and every seal after it stops matching. Same story as the M1 tamper demo.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useRef, useState } from "react";
import { Icon } from "../../components/Icon";
import { useDesktop } from "../../lib/media";
import { Eyebrow, fakeHash } from "./shared";

const BLOCKS = [
  { seq: 1, what: "Issue · A-1042", g: "18.235" },
  { seq: 2, what: "Issue · A-1043", g: "18.500" },
  { seq: 3, what: "Return · A-1042", g: "16.299" },
  { seq: 4, what: "Scrap · A-1042", g: "0.751" },
  { seq: 5, what: "Issue · A-1044", g: "42.110" },
];

export function Chain() {
  const root = useRef<HTMLElement>(null);
  const desktop = useDesktop();
  const [broken, setBroken] = useState(false);
  useGSAP(() => {
    const tl: gsap.core.Timeline = gsap.timeline({
      scrollTrigger: desktop
        ? { trigger: root.current, start: "top top", end: "+=180%", pin: true, scrub: 0.7 }
        : { trigger: root.current, start: "top 70%", end: "bottom 60%", scrub: 0.7 },
      // the edit "lands" halfway through the flip; works the same scrolling up or down
      onUpdate: () => setBroken(tl.time() >= (tl.labels.landed ?? Infinity)),
    });
    tl.from(".c-blk", { y: 40, autoAlpha: 0, rotateX: -50, stagger: 0.25, duration: 0.5 })
      .from(".c-lnk", { scaleX: 0, scaleY: 0, stagger: 0.25, duration: 0.3 }, 0.3)
      .to({}, { duration: 0.4 })
      .to(".c-edit", { rotateX: 360, duration: 0.6, ease: "power2.inOut" })
      .addLabel("landed", "-=0.3")
      .to(".c-after", { borderColor: "#A3332A", backgroundColor: "rgba(163,51,42,.12)", stagger: 0.12, duration: 0.3 }, "+=0.05")
      .to(".c-lnk-after", { scaleX: 0.25, scaleY: 0.25, backgroundColor: "#A3332A", stagger: 0.12, duration: 0.3 }, "<")
      .to({}, { duration: 0.6 });
  }, { scope: root, dependencies: [desktop], revertOnUpdate: true });

  return (
    <section id="ledger" ref={root} className="relative flex min-h-dvh flex-col justify-center overflow-hidden bg-cream py-20">
      <div className="mx-auto w-full max-w-7xl px-5 lg:px-10">
        <Eyebrow n="04">The ledger</Eyebrow>
        <h2 className="mt-4 max-w-3xl text-[clamp(2.2rem,4.4vw,3.8rem)] leading-[1.05]">Change one gram, and every seal after it breaks.</h2>
        <p className="mt-4 max-w-2xl text-lg text-muted">
          Each entry stores the fingerprint (SHA-256) of the entry before it. The database refuses edits and deletes, and anyone can re-check the whole chain in a second.
        </p>
        <div className="mt-12 flex flex-col items-stretch gap-0 [perspective:900px] lg:flex-row lg:items-center">
          {BLOCKS.map((b, i) => {
            const after = i >= 1;
            return (
              <div key={b.seq} className="flex flex-col items-center lg:flex-row">
                <div className={`c-blk ${i === 1 ? "c-edit" : ""} ${after ? "c-after" : ""} w-full rounded-2xl border-2 border-gold/60 bg-white p-4 shadow-sm lg:w-48`}>
                  <div className="flex items-center justify-between text-xs text-muted">
                    <span className="font-semibold text-ink">#{b.seq}</span><span>{b.what}</span>
                  </div>
                  <p className="num mt-1 font-display text-2xl">
                    {i === 1 && broken ? <span className="text-bad">19.000</span> : b.g} g
                    {i === 1 && broken && <s className="ml-2 font-sans text-sm text-muted">18.500</s>}
                  </p>
                  <p className="mt-1 truncate font-mono text-[11px] text-gold-deep">prev {fakeHash(b.seq).slice(0, 8)}…</p>
                  <p className="truncate font-mono text-[11px] text-muted">self {fakeHash(b.seq + 1).slice(0, 8)}…</p>
                </div>
                {i < BLOCKS.length - 1 && (
                  <span className={`c-lnk ${i >= 1 ? "c-lnk-after" : ""} block h-6 w-0.5 bg-gold lg:h-0.5 lg:w-8`} aria-hidden />
                )}
              </div>
            );
          })}
        </div>
        <div className={`c-verdict mt-10 inline-flex items-center gap-3 rounded-2xl px-5 py-4 text-lg font-semibold ${broken ? "bg-bad text-cream" : "bg-ok/10 text-ok"}`}>
          <Icon name={broken ? "alert" : "shield"} className="size-6" />
          {broken ? "Verify: chain broken at entry 2. The edit is caught." : "Verify: chain intact"}
        </div>
        <p className="mt-3 text-sm text-muted">Illustration of the live check in the app's Control Room (M7). Fingerprints shortened.</p>
      </div>
    </section>
  );
}
