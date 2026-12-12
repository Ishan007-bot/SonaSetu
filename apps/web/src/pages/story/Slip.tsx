// § 02 From slip to sealed record: the same facts, before and after. The card follows the pointer
// (TiltedCard) and turns over by itself as you scroll past it, or on tap.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useRef, useState } from "react";
import TiltedCard from "../../components/bits/TiltedCard";
import { Icon } from "../../components/Icon";
import { useDesktop } from "../../lib/media";
import { Eyebrow, fakeHash } from "./shared";

function PaperSlip() {
  return (
    <div className="h-full bg-[#f6efdc] p-7 text-[#3b3226] [background-image:repeating-linear-gradient(#f6efdc_0_31px,#d8cbb0_31px_32px)]">
      <p className="font-display text-sm uppercase tracking-[0.2em] text-[#8a7a5c]">Kacha slip</p>
      <div className="mt-6 grid gap-[14px] font-[cursive] text-2xl leading-[18px]" style={{ fontFamily: "'Segoe Print','Bradley Hand',cursive" }}>
        <p>12/12 — Jhumka</p>
        <p>Sona 19.9 (approx)</p>
        <p>Karigar — R.</p>
        <p className="line-through decoration-2">wastage ?</p>
        <p>bal. later</p>
      </div>
      <p className="mt-8 text-sm text-[#8a7a5c]">No photo. No purity. No signature. Easy to change.</p>
    </div>
  );
}

function SealedCard() {
  const rows = [["Order", "A-1042 · filigree jhumka"], ["Gross", "19.907 g (photo, two readers agree)"], ["Purity", "916 declared"],
    ["Fine gold", "18.235 g"], ["Wastage allowed", "4% (agreed terms)"], ["Card in photo", "QR matched ✓"]];
  return (
    <div className="h-full bg-ink p-7 text-cream">
      <div className="flex items-center justify-between">
        <p className="font-display text-sm uppercase tracking-[0.2em] text-gold-soft/70">Sealed entry</p>
        <Icon name="shield" className="size-6 text-gold" />
      </div>
      <dl className="mt-5 grid gap-2.5 text-sm">
        {rows.map(([k, v]) => (
          <div key={k} className="flex justify-between gap-4 border-b border-white/10 pb-2"><dt className="text-cream/55">{k}</dt><dd className="text-right font-medium">{v}</dd></div>
        ))}
      </dl>
      <p className="mt-4 font-mono text-[11px] leading-relaxed text-gold-soft/80 break-all">{fakeHash(7, 64)}</p>
    </div>
  );
}

const POINTS = [
  ["scale", "The weight comes from a photo of the scale", "Two separate readers must agree on the digits, or the jeweller types them and the mismatch is logged."],
  ["qr", "The order card is in the same photo", "A QR code ties the gold on the pan to the right order. A wrong card is flagged."],
  ["lock", "It is sealed, not written", "Each entry carries the fingerprint of the one before it. Edits cannot hide."],
  ["sync", "It works without internet", "Entries wait on the phone and seal themselves when the network is back."],
];

export function Slip() {
  const root = useRef<HTMLElement>(null);
  const [flipped, setFlipped] = useState(false);
  const desktop = useDesktop();
  useGSAP(() => {
    ScrollTrigger.create({ trigger: ".slip-card", start: "center 55%", onEnter: () => setFlipped(true), onLeaveBack: () => setFlipped(false) });
    gsap.from(".slip-pt", { x: -30, autoAlpha: 0, stagger: 0.12, duration: 0.7, scrollTrigger: { trigger: ".slip-pts", start: "top 80%", once: true } });
  }, { scope: root });
  const size = desktop ? { w: "400px", h: "480px" } : { w: "320px", h: "440px" };
  return (
    <section ref={root} className="relative bg-paper py-28">
      <div className="mx-auto grid max-w-7xl items-center gap-14 px-5 lg:grid-cols-2 lg:px-10">
        <div>
          <Eyebrow n="02">From slip to sealed record</Eyebrow>
          <h2 className="mt-5 text-[clamp(2.2rem,4.4vw,3.8rem)] leading-[1.05]">The same facts. None of the doubt.</h2>
          <ul className="slip-pts mt-10 grid gap-6">
            {POINTS.map(([icon, t, d]) => (
              <li key={t} className="slip-pt flex gap-4">
                <span className="grid size-12 shrink-0 place-items-center rounded-2xl bg-ink text-gold"><Icon name={icon} /></span>
                <span><span className="block text-lg font-semibold">{t}</span><span className="block text-muted">{d}</span></span>
              </li>
            ))}
          </ul>
        </div>
        <div className="slip-card flex flex-col items-center gap-4">
          <TiltedCard imageWidth={size.w} imageHeight={size.h} containerWidth="100%" containerHeight={`calc(${size.h} + 40px)`}
            rotateAmplitude={9} scaleOnHover={1.03} showTooltip={false} flipOnClick flipped={flipped} onFlip={setFlipped}
            backContent={<SealedCard />} radius={24} glare={0.3} glareColor="#F1D9A6" shadow={0.6}>
            <PaperSlip />
          </TiltedCard>
          <p className="text-sm text-muted">{desktop ? "Move your pointer over the card · click to turn it over" : "Tap the card to turn it over"}</p>
        </div>
      </div>
    </section>
  );
}
