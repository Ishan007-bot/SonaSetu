// The recovered gold going home (build.md 8.1 Refiner row, M10): gold particles leave the lot along curved motion
// paths (GSAP MotionPathPlugin) and land on each order card in proportion to its share; as they land the card's
// unexplained loss counts down (React Bits CountUp, e.g. A-1042 6.5% -> 3.1%) and its bar shrinks. The rest falls
// into "unattributed". The cards arrive from the plan list with GSAP Flip. The sums line proves nothing was lost.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { MotionPathPlugin } from "gsap/MotionPathPlugin";
import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import CountUp from "../../components/bits/CountUp";
import { Icon } from "../../components/Icon";
import type { Lot, LotOrder } from "../../lib/api";
import { mgToGrams } from "../../lib/gold";
import { useReducedMotion } from "../../motion/reduced";

gsap.registerPlugin(MotionPathPlugin);

const pct = (ppt: number) => (ppt / 10).toFixed(1);

function OrderCardLanding({ o, landed, hero }: { o: LotOrder; landed: boolean; hero: boolean }) {
  const before = Math.max(o.unexplained_before_ppt, 0), after = Math.max(o.unexplained_after_ppt, 0);
  return (
    <div data-flip-id={`lot-${o.code}`} data-target={o.code} data-testid={`lot-order-${o.code}`} data-before={o.unexplained_before_ppt}
      className={`lot-order relative overflow-hidden rounded-[1.4rem] border p-4 transition-colors duration-700 ${
        landed ? "border-gold/70 bg-white shadow-[0_18px_40px_-20px_rgba(168,118,31,.6)]" : "border-line bg-white/80"} ${hero ? "ring-2 ring-gold/40" : ""}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="font-display text-2xl">{o.code}</p>
          <p className="truncate text-sm text-muted">{o.design ?? o.process} · {o.process.replace("_", " ")}</p>
        </div>
        <span className={`land-chip chip !py-1 text-sm ${landed ? "bg-gold text-ink" : "bg-line text-muted"}`} data-testid="share">
          +{mgToGrams(o.share_mg)} g
        </span>
      </div>
      <div className="mt-4 flex items-end gap-2">
        <p className="font-display text-4xl num" data-testid="unexplained-after" data-ppt={landed ? after : before}>
          {landed ? <CountUp from={before / 10} to={after / 10} duration={1.4} decimals={1} separator="" /> : pct(before)}
          <span className="ml-0.5 text-lg text-muted">%</span>
        </p>
        <p className="pb-1.5 text-sm text-muted">unexplained{landed ? <> · was <s>{pct(before)}%</s></> : null}</p>
      </div>
      <div className="mt-3 h-2 overflow-hidden rounded-full bg-line/70">
        <span className="unexpl-bar block h-full rounded-full bg-gradient-to-r from-[#c98a2b] to-[#9a5b00]"
          style={{ width: `${Math.min(100, (landed ? after : before) / Math.max(before, 1) * 100)}%`, transition: "width 1.4s cubic-bezier(.2,.8,.2,1)" }} />
      </div>
      <p className="mt-2 text-xs text-muted">observed loss {mgToGrams(o.observed_loss_mg)} g of {mgToGrams(o.issued_mg)} g fine · now explained {mgToGrams(o.observed_loss_mg - Math.max(o.unexplained_after_mg, 0))} g</p>
    </div>
  );
}

export function Pour({ lot, heroCode = "A-1042", onDone }: { lot: Lot; heroCode?: string; onDone?: () => void }) {
  const root = useRef<HTMLDivElement>(null);
  const reduced = useReducedMotion();
  const [landed, setLanded] = useState<Set<string>>(() => new Set(reduced ? [...lot.orders.map((o) => o.code), "__un"] : []));
  const [drained, setDrained] = useState(reduced);
  const byShop = new Map<string, LotOrder[]>();
  for (const o of lot.orders) byShop.set(o.shop_name, [...(byShop.get(o.shop_name) ?? []), o]);

  useGSAP(() => {
    if (reduced || !root.current) return;
    const box = root.current.getBoundingClientRect();
    const ingot = root.current.querySelector<HTMLElement>(".lot-ingot")!.getBoundingClientRect();
    const from = { x: ingot.left - box.left + ingot.width / 2, y: ingot.top - box.top + ingot.height / 2 };
    const layer = root.current.querySelector<HTMLElement>(".particles")!;
    const targets = [...lot.orders.map((o) => ({ key: o.code, mg: o.share_mg })), { key: "__un", mg: lot.unattributed_mg }]
      .filter((t) => t.mg > 0);
    const tl = gsap.timeline({ delay: 0.5, onComplete: () => { setDrained(true); onDone?.(); } });
    gsap.fromTo(".lot-fill", { scaleY: 1 }, { scaleY: 0.04, transformOrigin: "50% 100%", duration: 2.6, delay: 0.6, ease: "power1.inOut" });
    targets.forEach((t, ti) => {
      const el = root.current!.querySelector<HTMLElement>(`[data-target="${t.key}"]`);
      if (!el) return;
      const r = el.getBoundingClientRect();
      const to = { x: r.left - box.left + r.width * 0.82, y: r.top - box.top + 22 };
      const n = Math.max(4, Math.min(26, Math.round((t.mg / lot.recovered_mg) * 46)));
      const dots: HTMLElement[] = [];
      for (let i = 0; i < n; i++) {
        const d = document.createElement("span");
        const s = 5 + Math.random() * 6;
        d.className = "pointer-events-none absolute rounded-full";
        Object.assign(d.style, {
          width: `${s}px`, height: `${s}px`, left: "0px", top: "0px",
          background: "radial-gradient(circle at 35% 35%, #fff3cf, #D9A441 55%, #8a5a1c)",
          boxShadow: "0 0 10px 2px rgba(217,164,65,.55)", opacity: "0",
        });
        layer.appendChild(d);
        dots.push(d);
      }
      const lift = Math.min(from.y, to.y) - 80 - Math.random() * 60;
      dots.forEach((d, i) => {
        const wob = (Math.random() - 0.5) * 120;
        tl.fromTo(d, { x: from.x, y: from.y, opacity: 0, scale: 0.4 }, {
          opacity: 1, scale: 1, duration: 1.25 + Math.random() * 0.4, ease: "power2.inOut",
          motionPath: { path: [{ x: from.x, y: from.y }, { x: (from.x + to.x) / 2 + wob, y: lift }, { x: to.x + (Math.random() - 0.5) * 30, y: to.y }], curviness: 1.25 },
          onComplete: () => { gsap.to(d, { opacity: 0, scale: 0.2, duration: 0.25, onComplete: () => d.remove() }); },
        }, 0.25 * ti + i * 0.045);
      });
      tl.add(() => {
        setLanded((s) => new Set(s).add(t.key));
        gsap.fromTo(el, { scale: 1.045 }, { scale: 1, duration: 0.7, ease: "elastic.out(1, 0.4)" });
      }, 0.25 * ti + (n - 1) * 0.045 + 1.3);
    });
  }, { scope: root, dependencies: [lot.id] });

  const exact = lot.allocated_mg + lot.unattributed_mg === lot.recovered_mg;
  return (
    <div ref={root} className="relative grid gap-6 lg:grid-cols-[minmax(0,18rem)_minmax(0,1fr)]" data-testid="pour" data-done={drained}>
      <div className="particles pointer-events-none absolute inset-0 z-20" aria-hidden />
      <aside className="grid content-start gap-4">
        <div className="lot-ingot relative overflow-hidden rounded-[1.6rem] bg-ink p-5 text-cream">
          <span className="lot-fill absolute inset-0 bg-gradient-to-t from-gold/45 via-gold/20 to-transparent" aria-hidden />
          <div className="relative">
            <p className="label !text-gold-soft/70">{lot.refiner_name}</p>
            <p className="mt-1 font-mono text-sm text-cream/70">{lot.lot_no}</p>
            <p className="mt-4 font-display text-5xl text-gold num">{mgToGrams(lot.recovered_mg)}<span className="ml-1 text-xl text-cream/70">g</span></p>
            <p className="text-sm text-cream/70">fine gold recovered from {lot.karigar_name?.replace(" (demo)", "") ?? "the karigar"}'s sweepings</p>
            <p className="mt-3 text-xs text-cream/50">{lot.period_start} → {lot.period_end}{lot.gross_mg ? ` · ${mgToGrams(lot.gross_mg)} g at ${lot.fineness_ppt}` : ""}</p>
          </div>
        </div>
        <div data-target="__un" data-testid="unattributed"
          className={`rounded-[1.4rem] border border-dashed p-4 transition-colors duration-700 ${landed.has("__un") ? "border-gold-deep bg-gold/10" : "border-line bg-white/60"}`}>
          <p className="label">Unattributed</p>
          <p className="mt-1 font-display text-3xl num">{mgToGrams(lot.unattributed_mg)} g</p>
          <p className="text-sm text-muted">
            {lot.declared_off_platform_mg > 0 ? `his declared ${mgToGrams(lot.declared_off_platform_mg)} g of outside work takes its share; ` : ""}
            rounding crumbs and anything above an order's loss stay here, not forced onto an order.
          </p>
        </div>
      </aside>
      <div className="grid content-start gap-5">
        {[...byShop.entries()].map(([shop, orders]) => (
          <section key={shop} className="grid gap-3">
            <p className="flex items-center gap-2 text-sm font-semibold text-muted"><Icon name="store" className="size-4" />{shop}</p>
            <div className="grid gap-3 sm:grid-cols-2">
              {orders.map((o) => <OrderCardLanding key={o.code} o={o} landed={landed.has(o.code)} hero={o.code === heroCode} />)}
            </div>
          </section>
        ))}
        <div className={`flex flex-wrap items-center gap-x-3 gap-y-1 rounded-2xl px-4 py-3 font-mono text-sm transition-opacity duration-700 ${drained ? "bg-ok/10 text-ok opacity-100" : "opacity-40"}`} data-testid="sums" data-exact={exact}>
          {lot.orders.map((o) => <span key={o.code}>{mgToGrams(o.share_mg)} <span className="text-muted">({o.code})</span> +</span>)}
          <span>{mgToGrams(lot.unattributed_mg)} <span className="text-muted">(unattributed)</span></span>
          <span>= {mgToGrams(lot.recovered_mg)} g {exact ? "✓ exact" : "✗"}</span>
        </div>
        {lot.orders.some((o) => o.code === heroCode) && (
          <Link to={`/j/orders/${heroCode}`} className="text-sm text-muted underline decoration-line underline-offset-4 hover:text-ink">Open {heroCode} in the jeweller's app</Link>
        )}
      </div>
    </div>
  );
}
