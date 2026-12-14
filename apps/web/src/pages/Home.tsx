// Jeweller home (plan.md screen 1; build.md 8.1). Laptop: bento dashboard. Phone: one column.
// Gold out (Vanta FOG + rolling Counter), quick figures, where orders are (GSAP bar), the live ledger
// chain, due-soon list, and the order grid with filter pills; cards glide between filters (GSAP Flip).
import { useGSAP } from "@gsap/react";
import { useQuery } from "@tanstack/react-query";
import gsap from "gsap";
import { Flip } from "gsap/Flip";
import { useLayoutEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import CountUp from "../components/bits/CountUp";
import Magnet from "../components/bits/Magnet";
import { ChainTile } from "../components/ChainTile";
import { GoldReadout } from "../components/GoldReadout";
import { Icon } from "../components/Icon";
import { daysLeft, OrderTile } from "../components/OrderTile";
import { GROUPS, StatusBar } from "../components/StatusBar";
import { api, type Order } from "../lib/api";
import { mgToGrams } from "../lib/gold";
import { cleanName, useKarigars, useOutbox } from "../lib/hooks";
import { useDesktop } from "../lib/media";
import { useSession } from "../lib/session";
import { VantaFog } from "../motion/VantaFog";

gsap.registerPlugin(Flip);

const FILTERS = [{ key: "all", label: "All orders", statuses: null as readonly string[] | null },
  ...GROUPS.map((g) => ({ key: g.key, label: g.label, statuses: g.statuses as readonly string[] }))];

function Kpi({ label, value, icon, hint }: { label: string; value: number; icon: string; hint: string }) {
  return (
    <div className="kpi card flex items-start gap-4 p-5">
      <span className="grid size-11 shrink-0 place-items-center rounded-2xl bg-ink text-gold"><Icon name={icon} /></span>
      <div className="min-w-0">
        <p className="text-sm text-muted">{label}</p>
        <p className="num font-display text-3xl leading-tight"><CountUp to={value} duration={1.1} /></p>
        <p className="truncate text-xs text-muted">{hint}</p>
      </div>
    </div>
  );
}

function OrderGrid({ orders, byId, localByCode }: {
  orders: Order[]; byId: ReturnType<typeof useKarigars>["byId"]; localByCode: Map<string, ReturnType<typeof useOutbox>[number]>;
}) {
  const [filter, setFilter] = useState("all");
  const grid = useRef<HTMLDivElement>(null);
  const pills = useRef<HTMLDivElement>(null);
  const pill = useRef<HTMLSpanElement>(null);
  const flipState = useRef<Flip.FlipState | null>(null);
  const active = FILTERS.find((f) => f.key === filter)!;
  const count = (f: (typeof FILTERS)[number]) => orders.filter((o) => !f.statuses || f.statuses.includes(o.status)).length;

  const choose = (key: string) => {
    if (key === filter) return;
    flipState.current = Flip.getState(grid.current!.querySelectorAll(".o-tile"));
    setFilter(key);
  };

  useLayoutEffect(() => {
    const btn = pills.current?.querySelector<HTMLElement>(`[data-f="${filter}"]`);
    if (btn && pill.current) gsap.to(pill.current, { x: btn.offsetLeft, width: btn.offsetWidth, autoAlpha: 1, duration: 0.5, ease: "elastic.out(1, 0.8)" });
    if (!flipState.current) return;
    Flip.from(flipState.current, {
      duration: 0.6, ease: "power3.inOut", absolute: true, scale: true,
      onEnter: (els) => gsap.fromTo(els, { autoAlpha: 0, scale: 0.85 }, { autoAlpha: 1, scale: 1, duration: 0.5, delay: 0.15 }),
      onLeave: (els) => gsap.to(els, { autoAlpha: 0, scale: 0.85, duration: 0.3 }),
    });
    flipState.current = null;
  }, [filter]);

  return (
    <section className="grid grid-cols-1 gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h2 className="text-3xl">Orders</h2>
        <div ref={pills} className="relative flex max-w-full gap-1 overflow-x-auto rounded-full border border-line bg-white/70 p-1" role="tablist">
          <span ref={pill} aria-hidden className="invisible absolute left-0 top-1 h-[calc(100%-0.5rem)] rounded-full bg-ink" />
          {FILTERS.map((f) => (
            <button key={f.key} data-f={f.key} role="tab" aria-selected={filter === f.key} onClick={() => choose(f.key)}
              className={`relative z-10 !min-h-[40px] whitespace-nowrap rounded-full px-4 text-sm font-semibold transition-colors ${filter === f.key ? "text-gold" : "text-muted hover:text-ink"}`}>
              {f.label} <span className="ml-1 opacity-60">{count(f)}</span>
            </button>
          ))}
        </div>
      </div>
      <div ref={grid} className="grid gap-3 md:grid-cols-2 2xl:grid-cols-3">
        {orders.map((o) => {
          const show = !active.statuses || active.statuses.includes(o.status);
          return (
            <div key={o.code} data-flip-id={o.code} className="o-tile" style={{ display: show ? undefined : "none" }}>
              <OrderTile order={o} karigar={byId.get(o.karigar_id)} local={localByCode.get(o.code)} />
            </div>
          );
        })}
      </div>
      {orders.length > 0 && count(active) === 0 && <p className="card p-6 text-center text-muted">No orders here right now.</p>}
    </section>
  );
}

export default function Home() {
  const session = useSession()!;
  const desktop = useDesktop();
  const summary = useQuery({ queryKey: ["summary", session.shopId], queryFn: () => api.summary(session.shopId) });
  const orders = useQuery({ queryKey: ["orders", session.shopId], queryFn: () => api.orders(session.shopId) });
  const { byId } = useKarigars(session.shopId);
  const outbox = useOutbox(session.shopId);
  const localByCode = new Map(outbox.map((i) => [i.order_code, i]));
  const root = useRef<HTMLDivElement>(null);

  // gold sealed on this phone but not yet on the server still counts as "out" (shown as pending)
  const pendingMg = outbox.filter((i) => i.status !== "synced" && i.status !== "failed").reduce((s, i) => s + i.fine_mg, 0);
  const goldOut = (summary.data?.gold_out_fine_mg ?? 0) + pendingMg;
  const by = summary.data?.orders_by_status ?? {};
  const open = (by.issued ?? 0) + (by.in_progress ?? 0);
  const list = orders.data ?? [];
  const dueSoon = (summary.data?.due_soon ?? []).map((c) => list.find((o) => o.code === c)).filter(Boolean) as Order[];

  useGSAP(() => {
    gsap.from(".bento > *", { y: 30, autoAlpha: 0, stagger: 0.07, duration: 0.7, ease: "expo.out", delay: 0.15 });
  }, { scope: root, dependencies: [desktop] });

  const hero = (
    <VantaFog className="flex h-full min-h-[17rem] flex-col rounded-[1.75rem] text-cream shadow-[0_30px_60px_-30px_rgba(28,24,18,0.8)]">
      <div className="flex h-full flex-col p-6 lg:p-8">
        <div className="flex items-start justify-between gap-3">
          <p className="label !text-gold-soft/80">Gold out with karigars</p>
          <span className="chip bg-white/10 text-xs text-cream/80">fine gold · 999</span>
        </div>
        <div className="mt-3 text-cream" data-testid="gold-out" aria-label={`${mgToGrams(goldOut)} grams of fine gold`}>
          <GoldReadout mg={goldOut} size={desktop ? 76 : 56} unit="g fine" color="#FAF6EE" />
        </div>
        <p className="mt-2 text-sm text-cream/70">
          {open} open order{open === 1 ? "" : "s"}
          {pendingMg > 0 && <> · {mgToGrams(pendingMg)} g waiting to seal</>}
          {summary.data && <> · {summary.data.ledger_entries} ledger entries</>}
        </p>
        {dueSoon.length > 0 && (
          <div className="mt-4 flex flex-wrap gap-2">
            {dueSoon.map((o) => (
              <Link key={o.code} to={`/j/orders/${o.code}`} className="chip bg-bad/90 text-cream hover:bg-bad">
                <Icon name="alert" className="size-4" /> {o.code} {daysLeft(o.due_date)?.label}
              </Link>
            ))}
          </div>
        )}
        <div className="mt-auto flex pt-6">
          <Magnet padding={60} magnetStrength={3} maxOffset={14}>
            <Link to="/j/issue" className="btn-gold h-14 px-7 text-lg" data-testid="cta-issue">
              <Icon name="scale" /> Issue gold
            </Link>
          </Magnet>
          <Link to="/j/return" className="btn-ghost ml-3 h-14 border-cream/30 px-6 text-lg text-cream hover:bg-white/10" data-testid="cta-return">
            <Icon name="down" /> Receive return
          </Link>
        </div>
      </div>
    </VantaFog>
  );

  return (
    <div ref={root} className="grid grid-cols-1 gap-8">
      {orders.isError && <p className="card p-4 text-bad">Orders could not load. Connect to the internet once to see them.</p>}

      {desktop ? (
        <div className="bento grid grid-cols-12 gap-5">
          <div className="col-span-7 row-span-2">{hero}</div>
          <div className="col-span-5"><Kpi label="Ready to issue" value={by.draft ?? 0} icon="scale" hint="Draft orders waiting for gold" /></div>
          <div className="col-span-5"><Kpi label="Due in the next 2 days" value={dueSoon.length} icon="clock" hint={dueSoon.map((o) => o.code).join(" · ") || "Nothing urgent"} /></div>
          <div className="col-span-5 card p-6">
            <p className="label">Where the orders are</p>
            <h2 className="mb-4 mt-1 text-2xl">{list.length} orders in this shop</h2>
            <StatusBar counts={by} />
          </div>
          <div className="col-span-7"><ChainTile shopId={session.shopId} orders={list} /></div>
          {dueSoon.length > 0 && (
            <div className="col-span-12 card p-6">
              <p className="label">Due soon</p>
              <ul className="mt-3 grid gap-3 md:grid-cols-3">
                {dueSoon.map((o) => (
                  <li key={o.code}>
                    <Link to={`/j/orders/${o.code}`} className="flex items-center gap-3 rounded-2xl border border-bad/20 bg-bad/5 p-3 hover:bg-bad/10">
                      <span className="grid size-10 place-items-center rounded-xl bg-bad text-cream"><Icon name="alert" className="size-5" /></span>
                      <span className="min-w-0">
                        <span className="block font-semibold">{o.code} · {o.design}</span>
                        <span className="block text-sm text-muted">{cleanName(byId.get(o.karigar_id)?.name)} · {daysLeft(o.due_date)?.label}</span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      ) : (
        <div className="bento grid grid-cols-1 gap-4">
          {hero}
          <div className="grid grid-cols-2 gap-3">
            <Kpi label="Ready to issue" value={by.draft ?? 0} icon="scale" hint="Drafts" />
            <Kpi label="Due soon" value={dueSoon.length} icon="clock" hint="Next 2 days" />
          </div>
          <div className="card p-5"><p className="label mb-3">Where the orders are</p><StatusBar counts={by} /></div>
        </div>
      )}

      {orders.isLoading ? <p className="text-muted">Loading orders…</p> : <OrderGrid orders={list} byId={byId} localByCode={localByCode} />}

      {!desktop && <ChainTile shopId={session.shopId} orders={list} />}
    </div>
  );
}
