// Hero: molten gold (Vanta WAVES), the headline strikes out "trust" and writes "a sealed record"
// (GSAP SplitText + a drawn strike line), and the A-1042 receipt floats in a TiltedCard.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { SplitText } from "gsap/SplitText";
import { useRef } from "react";
import { Link } from "react-router-dom";
import BlurText from "../../components/bits/BlurText";
import DecryptedText from "../../components/bits/DecryptedText";
import StarBorder from "../../components/bits/StarBorder";
import TiltedCard from "../../components/bits/TiltedCard";
import { Icon } from "../../components/Icon";
import { useDesktop } from "../../lib/media";
import { VantaBg } from "../../motion/VantaFog";
import { fakeHash, useJump } from "./shared";

gsap.registerPlugin(SplitText);

function Receipt() {
  return (
    <div className="relative flex h-full flex-col gap-3 bg-[linear-gradient(160deg,#2a2116,#1c1812_60%)] p-6 text-cream">
      <div className="flex items-center justify-between text-xs uppercase tracking-[0.18em] text-gold-soft/70">
        <span>Sealed entry #1</span><span className="chip bg-ok/20 !py-0.5 text-[11px] text-[#8fd6a8]">verified</span>
      </div>
      <p className="font-display text-4xl text-gold">A-1042</p>
      <p className="text-sm text-cream/70">Filigree jhumka · issued to karigar (demo)</p>
      <div className="grid grid-cols-2 gap-3 rounded-2xl bg-white/5 p-3 text-sm">
        <div><p className="text-cream/50">Gross</p><p className="num font-display text-xl">19.907 g</p></div>
        <div><p className="text-cream/50">Purity</p><p className="num font-display text-xl">916</p></div>
        <div className="col-span-2"><p className="text-cream/50">Fine gold</p><p className="num font-display text-3xl text-gold">18.235 g</p></div>
      </div>
      <div className="mt-auto">
        <p className="text-xs text-cream/50">Fingerprint</p>
        <DecryptedText text={fakeHash(1042, 32)} animateOn="view" sequential speed={28} revealDirection="start"
          className="font-mono text-xs text-gold-soft" encryptedClassName="font-mono text-xs text-cream/30" />
      </div>
    </div>
  );
}

export function Hero({ appHref }: { appHref: string }) {
  const root = useRef<HTMLDivElement>(null);
  const jump = useJump();
  const desktop = useDesktop();

  useGSAP(() => {
    const split = SplitText.create(".hero-line", { type: "words", mask: "words" });
    const tl = gsap.timeline({ delay: 0.2 });
    tl.from(".hero-eyebrow", { y: 16, autoAlpha: 0, duration: 0.6 })
      .from(split.words, { yPercent: 110, duration: 0.9, stagger: 0.06, ease: "expo.out" }, "-=0.2")
      .fromTo(".strike", { scaleX: 0 }, { scaleX: 1, duration: 0.5, ease: "power2.inOut" }, "+=0.15")
      .to(".struck", { color: "rgba(250,246,238,.35)", duration: 0.3 }, "<")
      .from(".hero-new", { y: 30, autoAlpha: 0, filter: "blur(8px)", duration: 0.8, ease: "expo.out" }, "-=0.1")
      .from(".hero-cta > *", { y: 20, autoAlpha: 0, stagger: 0.08, duration: 0.6 }, "-=0.4")
      .from(".hero-cue", { autoAlpha: 0, duration: 0.6 });
    gsap.to(".hero-cue-dot", { y: 14, repeat: -1, yoyo: true, duration: 0.9, ease: "sine.inOut" });
    // the hero sinks and blurs as the story begins
    gsap.to(".hero-inner", { yPercent: 12, autoAlpha: 0.25, ease: "none",
      scrollTrigger: { trigger: root.current, start: "top top", end: "bottom top", scrub: true } });
    return () => split.revert();
  }, { scope: root });

  return (
    <VantaBg kind="waves" className="min-h-dvh text-cream">
      <div ref={root} className="relative">
        <div aria-hidden className="pointer-events-none absolute inset-0 bg-[radial-gradient(80%_60%_at_20%_40%,rgba(28,24,18,.75),transparent_70%)]" />
        <div className="hero-inner relative mx-auto grid min-h-dvh max-w-7xl items-center gap-12 px-5 pb-24 pt-28 lg:grid-cols-[1.25fr_1fr] lg:px-10">
          <div>
            <p className="hero-eyebrow inline-flex items-center gap-2 rounded-full border border-gold/30 bg-ink/40 px-4 py-1.5 text-sm text-gold-soft backdrop-blur">
              <span className="size-2 animate-pulse rounded-full bg-gold" /> Tech4Bharat 2026 · Gold job-work ledger
            </p>
            <h1 className="mt-6 font-display text-[clamp(2.6rem,6.4vw,5.6rem)] font-semibold leading-[0.98] tracking-tight">
              <span className="hero-line block">Gold leaves the shop</span>
              <span className="hero-line block">on <span className="struck relative inline-block">trust<span className="strike absolute left-[-4%] top-[55%] block h-[0.09em] w-[108%] origin-left rounded bg-gold" /></span>.</span>
              <span className="hero-new block bg-gradient-to-r from-gold-soft via-gold to-gold-deep bg-clip-text text-transparent">Now it leaves on a sealed record.</span>
            </h1>
            <BlurText text="SonaSetu reads the scale from a photo, takes the karigar's reply as a voice note in Bengali, Kannada or Hindi, and seals every gram into a ledger nobody can quietly edit."
              className="mt-6 max-w-xl text-lg text-cream/80" delay={35} animateBy="words" direction="bottom" />
            <div className="hero-cta mt-8 flex flex-wrap items-center gap-3">
              <StarBorder as={Link} to={appHref} color="#F1D9A6" theme="dark" radius={999} thickness={1.5} sparkle
                backgroundColor="#D9A441" textColor="#1C1812" data-testid="story-open-app">
                <span className="flex items-center gap-2 px-3 py-1 text-lg font-semibold">Open the jeweller app <Icon name="arrow" /></span>
              </StarBorder>
              <button className="btn h-14 border border-cream/25 text-cream hover:bg-white/10" onClick={() => jump("journey")}>
                Follow one order
              </button>
            </div>
            <p className="hero-cta mt-6 flex flex-wrap gap-x-5 gap-y-2 text-sm text-cream/60">
              <span>✓ Works with no internet</span><span>✓ Two readers must agree on the scale</span><span>✓ Demo data is synthetic</span>
            </p>
          </div>
          {desktop && (
            <div className="hidden justify-center lg:flex">
              <TiltedCard imageWidth="360px" imageHeight="440px" containerHeight="480px" containerWidth="400px"
                rotateAmplitude={10} scaleOnHover={1.04} showTooltip={false} flipOnClick={false} floating
                glare={0.35} glareColor="#F1D9A6" radius={28} trackWindow intro introDelay={1.6}>
                <Receipt />
              </TiltedCard>
            </div>
          )}
        </div>
        <button className="hero-cue absolute bottom-8 left-1/2 hidden lg:flex -translate-x-1/2 flex-col items-center gap-2 text-xs uppercase tracking-[0.25em] text-cream/60"
          onClick={() => jump("problem")} aria-label="Scroll to the story">
          Scroll
          <span className="flex h-10 w-6 justify-center rounded-full border border-cream/40 pt-2"><span className="hero-cue-dot block size-1.5 rounded-full bg-gold" /></span>
        </button>
      </div>
    </VantaBg>
  );
}
