// Order map (build.md 8: "orders as cards moving through status columns"). When an event moves an order, GSAP
// Flip glides its card from the old column to the new one, so the jury sees gold change hands. A card glows
// while its agent is working.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { Flip } from "gsap/Flip";
import { useLayoutEffect, useRef } from "react";
import type { ControlSnapshot } from "../../lib/api";

gsap.registerPlugin(Flip);

const COLUMNS: { key: string; label: string; hint: string }[] = [
  { key: "draft", label: "Draft", hint: "not issued" },
  { key: "issued", label: "Out", hint: "with the karigar" },
  { key: "returned", label: "Back", hint: "returned, reconciled" },
  { key: "settled", label: "Settled", hint: "paid" },
];
const COLUMN_OF: Record<string, string> = {
  draft: "draft", issued: "issued", in_progress: "issued", disputed: "issued",
  returned: "returned", reconciled: "returned", settled: "settled",
};

type O = ControlSnapshot["orders"][number];

export function OrderMap({ orders, busy }: { orders: O[]; busy: Set<string> }) {
  const ref = useRef<HTMLDivElement>(null);
  const flipState = useRef<Flip.FlipState | null>(null);
  const signature = orders.map((o) => `${o.code}:${o.status}`).join("|");
  const shown = orders.filter((o) => COLUMN_OF[o.status]);

  // record where every card is before React moves it; animate from there after
  const last = useRef(signature);
  if (last.current !== signature && ref.current) {
    flipState.current = Flip.getState(ref.current.querySelectorAll(".ocard"));
    last.current = signature;
  }
  useLayoutEffect(() => {
    if (!flipState.current) return;
    Flip.from(flipState.current, {
      duration: 0.8, ease: "power3.inOut", absolute: true, nested: true,
      onEnter: (els) => gsap.fromTo(els, { autoAlpha: 0, scale: 0.85 }, { autoAlpha: 1, scale: 1, duration: 0.5 }),
    });
    flipState.current = null;
  }, [signature]);

  useGSAP(() => {
    gsap.from(".ocol", { y: 20, autoAlpha: 0, stagger: 0.08, duration: 0.6, ease: "power2.out" });
  }, { scope: ref });

  return (
    <section ref={ref} className="grid min-w-0 content-start gap-3 rounded-3xl bg-ink/85 p-4 text-cream ring-1 ring-white/10 backdrop-blur lg:p-5" data-testid="order-map">
      <header className="flex items-center gap-3">
        <h2 className="text-xl text-cream">Order map</h2>
        <span className="text-xs text-cream/55">{shown.length} orders</span>
      </header>
      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {COLUMNS.map((c) => {
          const here = shown.filter((o) => COLUMN_OF[o.status] === c.key);
          return (
            <div key={c.key} className="ocol flex min-h-40 min-w-0 flex-col gap-2 rounded-2xl bg-white/[0.04] p-2 ring-1 ring-white/10" data-col={c.key}>
              <div className="flex items-baseline justify-between px-1">
                <span className="truncate whitespace-nowrap text-sm font-semibold text-gold-soft">{c.label}</span>
                <span className="num text-xs text-cream/55">{here.length}</span>
              </div>
              <p className="px-1 text-[11px] text-cream/40">{c.hint}</p>
              <div className="flex max-h-[19rem] min-w-0 flex-col gap-2 overflow-y-auto pr-0.5">
                {here.map((o) => (
                  <div key={o.code} data-flip-id={o.code} data-code={o.code}
                    className={`ocard min-w-0 rounded-xl bg-ink-soft/70 px-2.5 py-2 ring-1 transition-shadow ${busy.has(o.code) ? "ring-gold shadow-[0_0_18px_rgba(217,164,65,.45)]" : "ring-white/10"}`}>
                    <div className="flex items-center justify-between gap-1">
                      <span className="num whitespace-nowrap text-sm font-semibold">{o.code}</span>
                      {busy.has(o.code) && <span className="size-2 animate-pulse rounded-full bg-gold" title="agent working" />}
                    </div>
                    <p className="truncate text-xs text-cream/60">{o.karigar ?? "—"}{o.process ? ` · ${o.process}` : ""}</p>
                    {o.status !== c.key && <p className="text-[11px] text-cream/45">{o.status.replace("_", " ")}</p>}
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
