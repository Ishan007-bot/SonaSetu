// Laptop only: the entry being built, beside the flow. Each line lights up as its step completes and
// the fine gold rolls to its value, so the jeweller sees exactly what will be sealed.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useRef } from "react";
import { GoldReadout } from "../../components/GoldReadout";
import { Icon } from "../../components/Icon";
import type { Karigar, Order } from "../../lib/api";
import { fineMg, gramsToMg } from "../../lib/gold";
import { cleanName } from "../../lib/hooks";
import type { Capture } from "./CameraCapture";
import type { ReadingChoice } from "./ReadingStep";

export function LiveReceipt({ step, order, karigar, capture, reading, online }: {
  step: number; order?: Order; karigar?: Karigar; capture: Capture | null; reading: ReadingChoice | null; online: boolean;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const gross = reading ? gramsToMg(reading.reading) : 0;
  const fine = reading ? fineMg(gross, reading.purity) : 0;
  const qrOk = !!(capture && order && capture.qr === order.qr_token);
  const rows: { done: boolean; label: string; value: string; warn?: boolean }[] = [
    { done: !!order, label: "Order", value: order ? `${order.code} · ${order.design ?? order.process}` : "Choose an order" },
    { done: !!order, label: "Karigar", value: order ? cleanName(karigar?.name) : "—" },
    { done: !!capture, label: "Order card", value: capture ? (qrOk ? "Matched in the photo" : capture.qr ? "Different card" : "Not in the photo") : "Waiting for photo", warn: !!capture && !qrOk },
    { done: !!reading, label: "Gross", value: reading ? `${reading.reading} g` : "—" },
    { done: !!reading, label: "Purity", value: reading ? `${reading.purity}` : "—" },
  ];

  useGSAP(() => {
    gsap.fromTo(".r-glare", { xPercent: -150 }, { xPercent: 350, duration: 1.6, ease: "power2.inOut", repeat: -1, repeatDelay: 4 });
    gsap.fromTo(".r-row[data-done='true'] .r-dot", { scale: 0.3 }, { scale: 1, duration: 0.5, ease: "back.out(3)", stagger: 0.05 });
  }, { scope: ref, dependencies: [step, !!capture, !!reading] });

  return (
    <div ref={ref} className="sticky top-24">
      <div className="relative overflow-hidden rounded-[28px] border border-[#3a3227] bg-ink shadow-[0_30px_60px_-30px_rgba(28,24,18,.8)]">
        <span aria-hidden className="r-glare pointer-events-none absolute inset-y-0 left-0 w-1/4 -skew-x-12 bg-gradient-to-r from-transparent via-gold-soft/15 to-transparent" />
        <div className="relative w-full p-7 text-cream">
          <div className="flex items-center justify-between">
            <p className="text-xs font-semibold uppercase tracking-[0.18em] text-gold-soft/70">Entry being sealed</p>
            <span className={`chip text-xs ${online ? "bg-ok/20 text-[#8fd6a8]" : "bg-white/10 text-cream/80"}`}>
              <Icon name={online ? "check" : "cloud-off"} className="size-3.5" /> {online ? "Online" : "Saved on this device"}
            </span>
          </div>
          <p className="mt-4 text-sm text-cream/55">Fine gold</p>
          <GoldReadout mg={fine} size={60} color="#D9A441" />
          <ul className="mt-6 grid grid-cols-1 gap-3">
            {rows.map((r) => (
              <li key={r.label} data-done={r.done} className="r-row flex min-w-0 items-center gap-3">
                <span className={`r-dot grid size-6 shrink-0 place-items-center rounded-full ${r.done ? (r.warn ? "bg-warn text-cream" : "bg-gold text-ink") : "border border-white/20"}`}>
                  {r.done && <Icon name={r.warn ? "alert" : "check"} className="size-3.5" />}
                </span>
                <span className="w-24 shrink-0 text-sm text-cream/55">{r.label}</span>
                <span className={`min-w-0 truncate ${r.done ? "text-cream" : "text-cream/35"}`}>{r.value}</span>
              </li>
            ))}
          </ul>
          <div className="mt-6 border-t border-white/10 pt-4 text-sm text-cream/55">
            {step < 4 ? "Sealing adds this entry to the shop's hash chain. It can never be edited, only corrected by a new entry." : "Ready. Press Seal to add it to the chain."}
          </div>
        </div>
      </div>
    </div>
  );
}
