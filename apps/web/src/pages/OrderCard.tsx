// Order card with the QR code. Printed, or shown on a second phone next to the scale pan, so the
// camera sees the order and the reading in one photo (build.md section 6.2). M9 adds the order detail:
// "Receive return" while the gold is out, the wastage verdict (mass-balance bar, usual-range gauge, the
// Wastage Explainer's words) once the piece is back, and the timeline of every event on the order.
import { useGSAP } from "@gsap/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import gsap from "gsap";
import { QRCodeSVG } from "qrcode.react";
import { useRef } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import CountUp from "../components/bits/CountUp";
import SpotlightCard from "../components/bits/SpotlightCard";
import TiltedCard from "../components/bits/TiltedCard";
import { ChallanRow } from "../components/ChallanRow";
import { Icon } from "../components/Icon";
import { daysLeft, StatusChip } from "../components/OrderTile";
import { GoldReadout } from "../components/GoldReadout";
import { api, HttpError, settlements, type OrderDetail } from "../lib/api";
import { mgToGrams } from "../lib/gold";
import { cleanName, useKarigars, useOutbox } from "../lib/hooks";
import { useDesktop } from "../lib/media";
import { useSession } from "../lib/session";
import { OrderTimeline } from "./receive/OrderTimeline";
import { Explanation, MassBalanceBar, VerdictChip, WastageGauge } from "./receive/Wastage";

export default function OrderCard() {
  const { code = "" } = useParams();
  const session = useSession()!;
  const q = useQuery({ queryKey: ["order", code], queryFn: () => api.order(code) });
  const { byId } = useKarigars(session.shopId);
  const mine = useOutbox(session.shopId).filter((i) => i.order_code === code);
  const local = mine.find((i) => i.kind !== "return");
  const returning = mine.find((i) => i.kind === "return" && i.status !== "failed");
  const shine = useRef<HTMLDivElement>(null);
  const bar = useRef<HTMLDivElement>(null);
  const desktop = useDesktop();

  useGSAP(() => {
    gsap.fromTo(".qr-shine", { xPercent: -120 }, { xPercent: 220, duration: 1.8, ease: "power2.inOut", repeat: -1, repeatDelay: 2.4 });
  }, { scope: shine, dependencies: [q.data?.qr_token, desktop] });
  useGSAP(() => {
    gsap.fromTo(".bal-seg", { scaleX: 0 }, { scaleX: 1, transformOrigin: "0% 50%", stagger: 0.15, duration: 0.9, ease: "expo.out" });
  }, { scope: bar, dependencies: [q.data?.balance.issued] });

  if (q.isLoading) return <p className="text-muted">Loading {code}…</p>;
  if (q.isError || !q.data) return <p className="text-bad">Order {code} could not load.</p>;
  const o = q.data;
  const due = daysLeft(o.due_date);

  return (
    <div className="grid gap-5">
      <Link to="/j" className="inline-flex items-center gap-2 text-muted"><Icon name="back" /> Home</Link>

      {desktop ? (
        <div className="grid items-center gap-10 lg:grid-cols-[auto_1fr]">
          <TiltedCard imageWidth="380px" imageHeight="520px" containerWidth="420px" containerHeight="560px" rotateAmplitude={12}
            scaleOnHover={1.04} showTooltip={false} flipOnClick radius={28} glare={0.4} glareColor="#F1D9A6"
            backContent={<CardBack />}>
            <div ref={shine} className="flex h-full flex-col items-center gap-5 bg-ink p-8 text-center text-cream">
              <p className="label !text-gold-soft/70">Order card</p>
              <div className="relative overflow-hidden rounded-2xl bg-cream p-3" data-testid="order-qr" data-token={o.qr_token}>
                <QRCodeSVG value={o.qr_token} size={220} bgColor="#FAF6EE" fgColor="#1C1812" level="M" />
                <span aria-hidden className="qr-shine pointer-events-none absolute inset-y-0 left-0 w-1/3 bg-gradient-to-r from-transparent via-white/70 to-transparent" />
              </div>
              <h1 className="text-5xl text-gold">{o.code}</h1>
              <p className="text-lg">{o.design}</p>
              <p className="mt-auto text-sm text-cream/55">Click to turn over</p>
            </div>
          </TiltedCard>
          <div className="grid gap-5">
            <div>
              <p className="label">{o.process.replace("_", " ")}</p>
              <h2 className="mt-1 text-4xl">{o.design}</h2>
              <p className="mt-1 text-lg text-muted">{cleanName(byId.get(o.karigar_id)?.name)}</p>
              <div className="mt-3 flex flex-wrap gap-2">
                <StatusChip status={local && local.status !== "synced" && o.status === "draft" ? local.status : o.status} />
                {due && <span className={`chip ${due.urgent ? "bg-bad text-cream" : "bg-line"}`}>{due.label}</span>}
              </div>
            </div>
            <Balance o={o} barRef={bar} />
            {o.status === "draft" && !local && (
              <Link to={`/j/issue?order=${o.code}`} className="btn-gold h-14 w-fit px-8 text-lg"><Icon name="scale" /> Issue gold for {o.code}</Link>
            )}
            {OUT.has(o.status) && !returning && (
              <Link to={`/j/orders/${o.code}/return`} className="btn-gold h-14 w-fit px-8 text-lg" data-testid="receive-return-cta"><Icon name="scale" /> Receive return for {o.code}</Link>
            )}
          </div>
        </div>
      ) : (
        <SpotlightCard theme="dark" spotlightColor="rgba(217,164,65,0.45)" intensity={0.4} className="!rounded-[1.6rem] !bg-ink text-cream">
          <div ref={shine} className="grid gap-5 p-6 sm:grid-cols-[auto_1fr]">
            <div className="relative mx-auto overflow-hidden rounded-2xl bg-cream p-3" data-testid="order-qr" data-token={o.qr_token}>
              <QRCodeSVG value={o.qr_token} size={176} bgColor="#FAF6EE" fgColor="#1C1812" level="M" />
              <span aria-hidden className="qr-shine pointer-events-none absolute inset-y-0 left-0 w-1/3 bg-gradient-to-r from-transparent via-white/70 to-transparent" />
            </div>
            <div className="min-w-0">
              <p className="label !text-gold-soft/70">Order card</p>
              <h1 className="mt-1 text-4xl text-gold">{o.code}</h1>
              <p className="mt-1 text-lg">{o.design}</p>
              <p className="text-cream/70">{cleanName(byId.get(o.karigar_id)?.name)} · {o.process.replace("_", " ")}</p>
              <div className="mt-3 flex flex-wrap gap-2">
                <StatusChip status={local && local.status !== "synced" && o.status === "draft" ? local.status : o.status} />
                {due && <span className={`chip ${due.urgent ? "bg-bad text-cream" : "bg-white/10"}`}>{due.label}</span>}
              </div>
            </div>
          </div>
        </SpotlightCard>

      )}
      {!desktop && <p className="text-muted">Place this card next to the scale pan. The camera checks it is the right order before the gold is weighed.</p>}

      {!desktop && <Balance o={o} barRef={bar} />}

      {!desktop && o.status === "draft" && !local && (
        <Link to={`/j/issue?order=${o.code}`} className="btn-gold h-14 text-lg"><Icon name="scale" /> Issue gold for {o.code}</Link>
      )}
      {!desktop && OUT.has(o.status) && !returning && (
        <Link to={`/j/orders/${o.code}/return`} className="btn-gold h-14 text-lg" data-testid="receive-return-cta"><Icon name="scale" /> Receive return for {o.code}</Link>
      )}
      {returning && returning.status !== "synced" && (
        <p className="card p-4 text-muted" data-testid="return-pending">The return is saved on this phone and seals itself when you are back online.</p>
      )}

      {["returned", "reconciled", "settled"].includes(o.status) && <SettlePanel code={o.code} status={o.status} />}
      {o.balance.piece > 0 && <WastagePanel o={o} />}

      <OrderChallans code={o.code} shopId={session.shopId} status={o.status} />
      <OrderTimeline code={o.code} version={`${o.status}-${o.ledger_entry_count}`} />
    </div>
  );
}

const OUT = new Set(["issued", "in_progress", "disputed"]);

/** Once the piece is back (M9): the verdict, the balance drawn as one bar, the gauge, and the explanation. */
function WastagePanel({ o }: { o: OrderDetail }) {
  const q = useQuery({ queryKey: ["assessment", o.code, o.ledger_entry_count], queryFn: () => api.assessment(o.code) });
  const a = q.data?.assessment;
  return (
    <section className="grid gap-4" data-testid="wastage-panel">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-2xl">Wastage</h2>
        {a && <VerdictChip a={a} />}
      </div>
      {a ? (
        <div className="grid gap-5 lg:grid-cols-2">
          <div className="card p-5"><MassBalanceBar b={a.balance} /></div>
          <div className="card p-5"><WastageGauge ppt={Math.max(0, a.balance.wastage_ppt)} range={a.range} allowance={a.allowance_ppt} flags={a.flags} /></div>
        </div>
      ) : <div className="card h-40 animate-pulse" />}
      <Explanation code={o.code} version={o.ledger_entry_count} />
    </section>
  );
}

/** The GST delivery challans for this order: one per movement of gold, made when it was sealed. */
function OrderChallans({ code, shopId, status }: { code: string; shopId: string; status: string }) {
  const q = useQuery({ queryKey: ["challans", shopId, "order", code, status], queryFn: () => api.challans(shopId, { order_code: code }) });
  const box = useRef<HTMLElement>(null);
  useGSAP(() => {
    gsap.fromTo(".challan-row", { autoAlpha: 0, y: 18, rotateX: -40, transformPerspective: 700, transformOrigin: "50% 0%" },
      { autoAlpha: 1, y: 0, rotateX: 0, stagger: 0.1, duration: 0.6, ease: "back.out(1.4)" });
  }, { scope: box, dependencies: [q.data?.length] });
  if (!q.data) return null;
  return (
    <section ref={box} className="grid grid-cols-1 gap-3" data-testid="order-challans">
      <div className="flex flex-wrap items-end justify-between gap-2">
        <h2 className="text-2xl">Delivery challans</h2>
        <Link to="/j/compliance" className="text-sm text-muted underline decoration-line underline-offset-4 hover:text-ink">All challans &amp; ITC-04</Link>
      </div>
      {q.data.length === 0 ? (
        <p className="card p-4 text-muted">No challan yet. One is made automatically when gold is issued for this order.</p>
      ) : (
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
          {q.data.map((c) => <ChallanRow key={c.id} c={c} showOrder={false} />)}
        </div>
      )}
    </section>
  );
}

function CardBack() {
  return (
    <div className="flex h-full flex-col gap-4 bg-cream p-8 text-ink">
      <p className="label">How to use this card</p>
      {[["1", "Print it, or show it on a second phone."], ["2", "Place it beside the scale pan."], ["3", "Photograph the scale display and the card together."], ["4", "The app checks it is the right order before the gold is sealed."]].map(([n, t]) => (
        <p key={n} className="flex gap-3 text-lg"><span className="grid size-8 shrink-0 place-items-center rounded-full bg-ink font-display text-gold">{n}</span>{t}</p>
      ))}
      <p className="mt-auto text-sm text-muted">Click to turn back</p>
    </div>
  );
}

/** The karigar's own word on the gold issued (M8): a voice "yes" from the karigar phone. */
function KarigarWord({ c }: { c: NonNullable<OrderDetail["karigar_confirmation"]> }) {
  const look = {
    confirmed: ["bg-ok/10 text-ok", "shield", "Karigar confirmed the weight"],
    disputed: ["bg-warn/10 text-warn", "alert", "Karigar says the weight is different"],
    waiting: ["bg-gold/10 text-gold-deep", "clock", "Waiting for the karigar's voice confirmation"],
  }[c.status] as [string, string, string];
  return (
    <p className={`flex items-center gap-2 rounded-xl px-3 py-2 text-sm font-semibold ${look[0]}`} data-testid="karigar-word" data-state={c.status}>
      <Icon name={look[1]} className="size-4" />{look[2]}
      <span className="ml-auto font-mono text-xs opacity-80">entry #{c.entry_seq}{c.method ? ` · ${c.method}` : ""}</span>
    </p>
  );
}

/** Where this order's gold is: issued, then piece, scrap and loss as one GSAP-drawn bar. */
function Balance({ o, barRef }: { o: OrderDetail; barRef: React.RefObject<HTMLDivElement | null> }) {
  const b = o.balance;
  if (b.issued <= 0) {
    return <div className="card p-5 text-muted">No gold issued yet. Once it is, this card shows where every milligram is.</div>;
  }
  const parts = [
    { label: "Finished piece", mg: b.piece, color: "#D9A441" },
    { label: "Scrap returned", mg: b.scrap, color: "#A8761F" },
    { label: "Recovered by refiner", mg: b.recovered, color: "#2F7A4F" },
    { label: b.piece > 0 ? "Unexplained" : "Still with the karigar", mg: b.piece > 0 ? b.unexplained : b.issued - b.piece - b.scrap, color: b.piece > 0 ? "#A3332A" : "#3a3227" },
  ].filter((p) => p.mg > 0);
  return (
    <div ref={barRef} className="card grid gap-4 p-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <p className="label">Issued (fine)</p>
          <GoldReadout mg={b.issued} size={44} />
        </div>
        <div className="text-right">
          <p className="label">Ledger entries</p>
          <p className="num font-display text-3xl"><CountUp to={o.ledger_entry_count} /></p>
        </div>
      </div>
      <div className="flex h-4 w-full gap-1 overflow-hidden rounded-full bg-line/50">
        {parts.map((p) => <span key={p.label} className="bal-seg block h-full rounded-full" style={{ width: `${(p.mg / b.issued) * 100}%`, background: p.color }} />)}
      </div>
      <ul className="grid gap-1.5 text-sm sm:grid-cols-2">
        {parts.map((p) => (
          <li key={p.label} className="flex items-center gap-2"><span className="size-3 rounded-full" style={{ background: p.color }} />
            <span className="flex-1 text-muted">{p.label}</span><span className="num font-semibold">{mgToGrams(p.mg)} g</span></li>
        ))}
      </ul>
      {o.karigar_confirmation && <KarigarWord c={o.karigar_confirmation} />}
      {b.piece > 0 && <p className="text-sm text-muted">Observed loss {(b.wastage_ppt / 10).toFixed(1)}% · unexplained {(b.unexplained_ppt / 10).toFixed(1)}%{o.terms ? ` · allowance ${(o.terms.wastage_allowance_ppt / 10).toFixed(1)}%` : ""}</p>}
    </div>
  );
}


/** M11: draft the settlement once the piece is back, or open the one in progress. */
function SettlePanel({ code, status }: { code: string; status: string }) {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["settlement-of", code], queryFn: () => settlements.forOrder(code) });
  const draft = useMutation({
    mutationFn: () => settlements.draft(code),
    onSuccess: (s) => { qc.invalidateQueries({ queryKey: ["order", code] }); navigate(`/j/settlements/${s.id}`); },
  });
  if (q.isLoading) return null;
  const s = q.data;
  if (s) {
    const paid = s.status === "paid";
    return (
      <Link to={`/j/settlements/${s.id}`} className="card flex items-center gap-4 p-4 hover:border-gold/60" data-testid="open-settlement">
        <span className={`grid size-12 place-items-center rounded-2xl ${paid ? "bg-ok text-cream" : "bg-gold/15 text-gold-deep"}`}><Icon name="rupee" /></span>
        <span className="flex-1">
          <span className="block font-semibold">Settlement · ₹{(s.total_paise / 100).toLocaleString("en-IN", { minimumFractionDigits: 2 })}</span>
          <span className="block text-sm text-muted">{paid ? `Paid · ${s.upi_ref} (simulated)` : s.status === "approved" ? "Both approved: ready to pay" : "Waiting for approvals"}</span>
        </span>
        <Icon name="arrow" className="size-5 text-gold" />
      </Link>
    );
  }
  if (status === "settled") return null;
  return (
    <div className="grid gap-2">
      <button className="btn-gold h-14 text-lg" onClick={() => draft.mutate()} disabled={draft.isPending} data-testid="settle-cta">
        <Icon name="rupee" /> {draft.isPending ? "The Settlement Agent is writing it up…" : `Draft the settlement for ${code}`}
      </button>
      {draft.error && <p className="text-sm text-bad">{draft.error instanceof HttpError ? draft.error.message : "Could not draft. Check the connection."}</p>}
    </div>
  );
}
