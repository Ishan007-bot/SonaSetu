// A gold line sweeping the scale display while the two readers work (GSAP, build.md 8.1).
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useRef } from "react";

export function ScanLine({ active }: { active: boolean }) {
  const ref = useRef<HTMLDivElement>(null);
  useGSAP(() => {
    if (!active) return;
    const tl = gsap.timeline({ repeat: -1, yoyo: true });
    tl.fromTo(".scan-beam", { top: "0%" }, { top: "100%", duration: 1.1, ease: "sine.inOut" })
      .fromTo(".scan-glow", { opacity: 0.25 }, { opacity: 0.6, duration: 1.1, ease: "sine.inOut" }, 0);
  }, { dependencies: [active], scope: ref, revertOnUpdate: true });
  if (!active) return null;
  return (
    <div ref={ref} aria-hidden className="pointer-events-none absolute inset-0 overflow-hidden rounded-xl">
      <div className="scan-glow absolute inset-0 bg-gradient-to-b from-gold/10 via-gold/25 to-gold/10" />
      <div className="scan-beam absolute left-0 right-0 h-[3px] -translate-y-1/2 bg-gold shadow-[0_0_18px_4px_rgba(217,164,65,0.8)]" />
    </div>
  );
}
