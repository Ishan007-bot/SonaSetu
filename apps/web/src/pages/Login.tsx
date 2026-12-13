// Demo sign-in: pick a role, then a shop; phone + OTP are mocked (build.md section 8).
import { useGSAP } from "@gsap/react";
import { useQuery } from "@tanstack/react-query";
import gsap from "gsap";
import { useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Mark, Wordmark } from "../components/AppShell";
import SplitText from "../components/bits/SplitText";
import Noise from "../components/bits/Noise";
import SpotlightCard from "../components/bits/SpotlightCard";
import { Icon } from "../components/Icon";
import { api, type Shop } from "../lib/api";
import { useDesktop } from "../lib/media";
import { signIn } from "../lib/session";
import { VantaFog } from "../motion/VantaFog";

const ROLES = [
  { key: "jeweller", title: "Jeweller or munim", text: "Issue gold, receive returns, settle", ready: true, icon: "store" },
  { key: "karigar", title: "Karigar", text: "Voice notes on WhatsApp (phone simulator)", ready: true, go: "/k-sim", icon: "user" },
  { key: "control", title: "Control Room", text: "Live agents and the ledger chain", ready: true, go: "/control", icon: "link" },
  { key: "refiner", title: "Refiner", text: "Upload lot slips", ready: false, when: "M10", icon: "scale" },
] as const;

const FACTS = [
  ["19.907 g", "read from a photo of the scale, by two readers that must agree"],
  ["18.235 g", "of fine gold sealed into a chain nobody can quietly edit"],
  ["6.5% → 3.1%", "unexplained loss once the refiner's recovery is traced back"],
  ["বাংলা · ಕನ್ನಡ · हिन्दी", "karigars confirm with a voice note, no app to learn"],
];

/** Laptop: the left half tells what the app does while the jeweller signs in. */
function StoryPanel() {
  const ref = useRef<HTMLDivElement>(null);
  useGSAP(() => {
    const items = gsap.utils.toArray<HTMLElement>(".fact");
    gsap.set(items, { autoAlpha: 0, y: 30 });
    const tl = gsap.timeline({ repeat: -1, delay: 1.2 });
    items.forEach((el) => tl.to(el, { autoAlpha: 1, y: 0, duration: 0.7, ease: "expo.out" }).to(el, { autoAlpha: 0, y: -30, duration: 0.5, ease: "power2.in" }, "+=2.6"));
  }, { scope: ref });
  return (
    <VantaFog className="sticky top-0 hidden h-dvh flex-col text-cream lg:flex">
      <div ref={ref} className="flex h-full flex-col p-12">
        <Link to="/" className="flex items-center gap-3"><Mark className="size-11" /><Wordmark size="text-3xl" /></Link>
        <div className="mt-auto">
          <SplitText text="Every gram of gold in job-work, accounted for." tag="h1" splitType="words" effect="rise" delay={45} duration={0.9} trigger="load"
            className="max-w-xl font-display text-[clamp(2.6rem,4vw,4rem)] font-semibold leading-[1.05]" textAlign="left" />
          <div className="relative mt-10 h-28 max-w-lg">
            {FACTS.map(([big, text]) => (
              <div key={big} className="fact absolute inset-0">
                <p className="font-display text-4xl text-gold">{big}</p>
                <p className="mt-2 text-lg text-cream/75">{text}</p>
              </div>
            ))}
          </div>
          <p className="mt-8 text-sm text-cream/50">Demo build · all shops, karigars and orders are synthetic.</p>
        </div>
      </div>
    </VantaFog>
  );
}

export default function Login() {
  const desktop = useDesktop();
  const root = useRef<HTMLDivElement>(null);
  const navigate = useNavigate();
  const [step, setStep] = useState<"role" | "phone" | "shop">("role");
  const [phone, setPhone] = useState("98450 12345");
  const [otp, setOtp] = useState("");
  const shops = useQuery({ queryKey: ["shops"], queryFn: api.shops, enabled: step === "shop" });

  useGSAP(() => {
    gsap.from(".reveal", { y: 28, autoAlpha: 0, stagger: 0.08, duration: 0.7 });
  }, { scope: root, dependencies: [step], revertOnUpdate: true });

  const choose = (s: Shop) => {
    signIn({ role: "jeweller", shopId: s.id, shopName: s.name.replace(/\s*\(demo\)\s*$/, ""), phone });
    navigate("/j");
  };

  return (
    <div className="min-h-dvh bg-ink lg:grid lg:grid-cols-[1.1fr_1fr]">
    {desktop && <StoryPanel />}
    <div ref={root} className="relative min-h-dvh overflow-hidden bg-ink text-cream">
      <div aria-hidden className="absolute -left-32 -top-32 size-96 rounded-full bg-gold/25 blur-3xl" />
      <div aria-hidden className="absolute -bottom-40 -right-24 size-[28rem] rounded-full bg-gold-deep/30 blur-3xl" />
      <Noise opacity={0.08} size={1.4} fps={8} blendMode="screen" />
      <div className="relative mx-auto flex min-h-dvh max-w-md flex-col px-5 py-10 lg:justify-center">
        {desktop ? (
          <div className="reveal">
            <p className="label !text-cream/50">Sign in</p>
            <h2 className="mt-2 text-4xl">Open your shop's ledger</h2>
          </div>
        ) : (
          <>
            <Link to="/" className="reveal flex items-center gap-3"><Mark className="size-11" /><Wordmark size="text-5xl" /></Link>
            <p className="reveal mt-3 max-w-xs font-display text-2xl leading-snug text-cream/90">
              Every gram of gold in job-work, accounted for.
            </p>
          </>
        )}

        {step === "role" && (
          <div className="mt-10 grid gap-3">
            <p className="reveal label !text-cream/60">Sign in as</p>
            {ROLES.map((r) => (
              <SpotlightCard key={r.key} theme="dark" spotlightColor="rgba(217,164,65,0.4)" intensity={0.35}
                className={`reveal !rounded-[1.25rem] ${r.ready ? "" : "opacity-60"}`}>
                <button disabled={!r.ready} onClick={() => ("go" in r ? navigate(r.go) : setStep("phone"))} data-testid={`role-${r.key}`}
                  className="flex w-full items-center gap-4 p-4 text-left disabled:cursor-not-allowed">
                  <span className="grid size-12 place-items-center rounded-2xl bg-gold/15 text-gold"><Icon name={r.icon} /></span>
                  <span className="flex-1">
                    <span className="block font-semibold">{r.title}</span>
                    <span className="block text-sm text-cream/65">{r.text}</span>
                  </span>
                  {r.ready || !("when" in r) ? <Icon name="arrow" className="size-5 text-gold" />
                    : <span className="chip bg-white/10 text-xs text-cream/70">Coming in {"when" in r ? r.when : ""}</span>}
                </button>
              </SpotlightCard>
            ))}
          </div>
        )}

        {step === "phone" && (
          <form className="mt-10 grid gap-4" onSubmit={(e) => { e.preventDefault(); setStep("shop"); }}>
            <label className="reveal grid gap-2">
              <span className="label !text-cream/60">Mobile number</span>
              <input value={phone} onChange={(e) => setPhone(e.target.value)} inputMode="tel"
                className="rounded-2xl border border-white/15 bg-white/5 px-4 text-lg text-cream outline-none focus:border-gold" />
            </label>
            <label className="reveal grid gap-2">
              <span className="label !text-cream/60">One-time code</span>
              <div className="flex gap-2">
                <input value={otp} onChange={(e) => setOtp(e.target.value)} inputMode="numeric" placeholder="6 digits"
                  className="flex-1 rounded-2xl border border-white/15 bg-white/5 px-4 text-lg tracking-[0.4em] text-cream outline-none focus:border-gold" />
                <button type="button" className="btn border border-white/20 text-cream" onClick={() => setOtp("246810")}>Send code</button>
              </div>
              <span className="text-sm text-cream/55">Demo: no SMS is sent. Tap "Send code" to fill it in.</span>
            </label>
            <button className="reveal btn-gold mt-2 h-14 text-lg" disabled={otp.length !== 6} data-testid="otp-continue">
              Continue <Icon name="arrow" />
            </button>
          </form>
        )}

        {step === "shop" && (
          <div className="mt-10 grid gap-3">
            <p className="reveal label !text-cream/60">Choose your shop</p>
            {shops.isLoading && <p className="reveal text-cream/70">Loading shops…</p>}
            {shops.isError && <p className="reveal text-bad">Could not reach the server. Connect once to sign in.</p>}
            {shops.data?.map((s) => (
              <SpotlightCard key={s.id} theme="dark" spotlightColor="rgba(217,164,65,0.4)" intensity={0.35} className="reveal !rounded-[1.25rem]">
                <button onClick={() => choose(s)} className="flex w-full items-center gap-4 p-4 text-left" data-testid="shop-option">
                  <span className="grid size-12 place-items-center rounded-2xl bg-gold/15 text-gold"><Icon name="store" /></span>
                  <span className="flex-1">
                    <span className="block font-semibold">{s.name.replace(/\s*\(demo\)\s*$/, "")}</span>
                    <span className="block text-sm text-cream/65">{s.address ?? ""}</span>
                  </span>
                  {s.synthetic && <span className="chip bg-white/10 text-xs text-cream/70">demo data</span>}
                </button>
              </SpotlightCard>
            ))}
          </div>
        )}
        <Link to="/" className="reveal mt-10 text-center text-sm text-cream/50 hover:text-gold">← See how SonaSetu works</Link>
      </div>
    </div>
    </div>
  );
}
