// Settlement (plan.md screen 5; build.md 5.8, route /j/settlements/:id; M11).
// Lines computed by code with the Settlement Agent's reasons; two approvals on a React Bits Stepper (the jeweller
// here, the karigar by voice on WhatsApp); the money counts up (CountUp); ClickSpark on approve; paying stays locked
// until both have said yes, and the UPI reference is labelled simulated. Polls while it waits for the karigar.
import { useGSAP } from "@gsap/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import gsap from "gsap";
import { useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import ClickSpark from "../../components/bits/ClickSpark";
import CountUp from "../../components/bits/CountUp";
import Stepper, { Step } from "../../components/bits/Stepper";
import { Icon } from "../../components/Icon";
import { HttpError, settlements, type SettlementLine, type SettlementView } from "../../lib/api";
import { mgToGrams } from "../../lib/gold";
import { MODE_CHIP } from "../receive/Wastage";

const STEPPER_STYLE = {
  "--stepper-solid": "#1C1812", "--stepper-solid-ink": "#D9A441", "--stepper-ink": "#1C1812",
  "--stepper-muted": "rgba(28,24,18,.55)", "--stepper-frame": "rgba(255,255,255,.6)",
  "--stepper-well": "rgba(28,24,18,.05)", "--stepper-tile": "linear-gradient(180deg,#fff 0%,#faf6ee 100%)",
} as React.CSSProperties;
const LINE_NAME: Record<SettlementLine["code"], string> = {
  LABOUR: "Labour", GST_5PCT_ON_JOBWORK: "GST 5% on job work",
  WASTAGE_WITHIN_ALLOWANCE_MG: "Loss within the allowance", EXCESS_LOSS_FOR_DISCUSSION_MG: "Loss beyond the allowance",
};
const rupees = (p: number) => `₹${(p / 100).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
const STATUS: Record<SettlementView["status"], [string, string]> = {
  pending_approval: ["Waiting for approvals", "bg-gold/15 text-gold-deep"], approved: ["Both approved", "bg-ok/15 text-ok"],
  paid: ["Paid (simulated)", "bg-ok text-cream"], rejected: ["Not agreed", "bg-warn/15 text-warn"],
};

function stepOf(s: SettlementView): number {
  if (s.status === "paid") return 4;
  if (!s.approvals.jeweller || s.approvals.jeweller.decision !== "approve") return 1;
  if (!s.approvals.karigar || s.approvals.karigar.decision !== "approve") return 2;
  return 3;
}

function Party({ who, a, waiting }: { who: string; a: SettlementView["approvals"]["jeweller"]; waiting: string }) {
  return (
    <div className="flex items-start gap-3 rounded-2xl border border-line bg-white/80 p-4" data-testid={`party-${who.toLowerCase()}`}
      data-decision={a?.decision ?? "waiting"}>
      <span className={`grid size-10 shrink-0 place-items-center rounded-full ${a?.decision === "approve" ? "bg-ok text-cream" : a ? "bg-warn text-cream" : "bg-line text-muted"}`}>
        <Icon name={a?.decision === "approve" ? "check" : a ? "alert" : "clock"} className="size-5" />
      </span>
      <span className="min-w-0">
        <span className="block font-semibold">{who}</span>
        <span className="block text-sm text-muted">
          {a ? `${a.decision === "approve" ? "Approved" : "Did not approve"} ${a.channel === "app" ? "in the app" : "by voice"}` : waiting}
        </span>
        {a?.transcript && <span className="mt-1 block font-display text-lg">“{a.transcript}”</span>}
      </span>
    </div>
  );
}

export default function Settlement() {
  const { id = "" } = useParams();
  const qc = useQueryClient();
  const root = useRef<HTMLDivElement>(null);
  const [err, setErr] = useState<string | null>(null);
  const q = useQuery({
    queryKey: ["settlement", id], queryFn: () => settlements.get(id),
    refetchInterval: (query) => (query.state.data && ["pending_approval", "approved"].includes(query.state.data.status) ? 3000 : false),
  });
  const done = (v: SettlementView) => { qc.setQueryData(["settlement", id], v); qc.invalidateQueries({ queryKey: ["order", v.order_code] }); setErr(null); };
  const fail = (e: unknown) => setErr(e instanceof HttpError ? e.message : "No connection. Try again when online.");
  const decide = useMutation({ mutationFn: (d: "approve" | "reject") => settlements.decide(id, d), onSuccess: done, onError: fail });
  const pay = useMutation({ mutationFn: () => settlements.pay(id), onSuccess: done, onError: fail });

  useGSAP(() => {
    gsap.from(".settle-line", { autoAlpha: 0, y: 18, stagger: 0.08, duration: 0.6, ease: "power3.out" });
  }, { scope: root, dependencies: [q.data?.id] });
  useGSAP(() => {
    if (q.data?.status === "paid") gsap.fromTo(".paid-receipt", { scale: 0.92, autoAlpha: 0 }, { scale: 1, autoAlpha: 1, duration: 0.8, ease: "back.out(1.7)" });
  }, { scope: root, dependencies: [q.data?.status] });

  if (q.isLoading) return <p className="p-6 text-muted">Loading the settlement…</p>;
  if (!q.data) return <p className="card m-6 p-6 text-muted">Settlement not found.</p>;
  const s = q.data;
  const step = stepOf(s);
  const [label, look] = STATUS[s.status];
  const kName = (s.karigar.name ?? "the karigar").replace(" (demo)", "").replace(" (e2e)", "");

  return (
    <div ref={root} className="mx-auto grid max-w-5xl gap-6 pb-10" data-testid="settlement" data-status={s.status}>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <Link to={`/j/orders/${s.order_code}`} className="label inline-flex items-center gap-1 hover:text-gold-deep"><Icon name="back" className="size-4" /> {s.order_code}</Link>
          <h1 className="mt-1 text-3xl lg:text-4xl">Settlement with {kName}</h1>
          <p className="text-muted">{s.process.replace("_", " ")}{s.design ? ` · ${s.design}` : ""}</p>
        </div>
        <span className={`chip ${look}`} data-testid="settlement-status">{label}</span>
      </div>

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        <section className="grid gap-4">
          <div className="rounded-[1.6rem] bg-ink p-6 text-cream">
            <p className="label !text-gold-soft/70">To pay {kName}</p>
            <p className="mt-1 font-display text-5xl text-gold num" data-testid="settlement-total" data-paise={s.total_paise}>
              <CountUp from={0} to={s.total_paise / 100} duration={1.4} decimals={2} separator="," prefix="₹" />
            </p>
            <p className="mt-2 text-cream/70">labour {rupees(s.labour_paise)} + GST {rupees(s.gst_paise)}. Gold losses are recorded in grams and never deducted from pay.</p>
          </div>
          <ul className="grid gap-3" data-testid="settlement-lines">
            {s.lines.map((l) => {
              const excess = l.code === "EXCESS_LOSS_FOR_DISCUSSION_MG";
              return (
                <li key={l.code} className={`settle-line rounded-2xl border bg-white/80 p-4 ${excess ? "border-warn/50" : "border-line"}`} data-code={l.code}>
                  <div className="flex items-baseline justify-between gap-3">
                    <span className="font-semibold">{LINE_NAME[l.code]}</span>
                    <span className={`font-mono ${excess ? "text-warn" : ""}`}>{l.paise !== undefined ? rupees(l.paise) : `${mgToGrams(l.mg ?? 0)} g`}</span>
                  </div>
                  <p className="mt-1 text-sm">{l.reason_jeweller}</p>
                  <p className="mt-1 text-sm text-muted">{l.reason_karigar}</p>
                  {excess && <p className="mt-2 chip bg-warn/10 text-xs text-warn">For a talk, not a deduction</p>}
                </li>
              );
            })}
          </ul>
          <p className="flex items-center gap-2 text-xs text-muted">
            <span className={`chip !py-0.5 ${MODE_CHIP.live}`}>Settlement Agent</span> words each line; code computed every amount.
          </p>
        </section>

        <section className="grid gap-4">
          <Stepper step={step} showFooter={false} theme="light" frame={false} width="100%" indicator="numbers"
            transition="fade" disableStepIndicators style={STEPPER_STYLE}>
            <Step><p className="pt-2 text-muted">1 · You approve in the app.</p></Step>
            <Step><p className="pt-2 text-muted">2 · {kName} says “haan” to the account read out on WhatsApp.</p></Step>
            <Step><p className="pt-2 text-muted">3 · Both said yes: pay by UPI.</p></Step>
          </Stepper>

          <Party who="You (jeweller)" a={s.approvals.jeweller} waiting="Waiting for you" />
          <Party who={kName} a={s.approvals.karigar} waiting="Asked by voice, waiting for the answer" />
          {s.karigar_summary && !s.approvals.karigar && (
            <p className="rounded-2xl bg-gold/10 p-4 text-sm">
              <span className="label">Read out to {kName}</span><br />{s.karigar_summary}
              <Link to={`/k-sim?shop=${s.shop_id}&k=${s.karigar.id}`} className="mt-2 flex items-center gap-1 font-semibold text-gold-deep"><Icon name="phone" className="size-4" /> Open the karigar's phone</Link>
            </p>
          )}

          {err && <p className="card border-bad/40 p-3 text-bad" role="alert">{err}</p>}

          {s.status === "pending_approval" && !s.approvals.jeweller && (
            <div className="grid grid-cols-[1fr_auto] gap-3">
              <ClickSpark sparkColor="#D9A441" sparkCount={12} sparkRadius={28}>
                <button className="btn-gold h-14 w-full text-lg" onClick={() => decide.mutate("approve")} disabled={decide.isPending} data-testid="approve">
                  <Icon name="check" /> Approve {rupees(s.total_paise)}
                </button>
              </ClickSpark>
              <button className="btn-ghost h-14 px-5" onClick={() => decide.mutate("reject")} disabled={decide.isPending} data-testid="reject">Not agreed</button>
            </div>
          )}

          {s.status !== "paid" && s.status !== "rejected" && (
            <button className="btn-gold h-14 text-lg disabled:cursor-not-allowed disabled:opacity-40" onClick={() => pay.mutate()}
              disabled={!s.can_pay || pay.isPending} data-testid="pay">
              <Icon name="rupee" /> {s.can_pay ? `Pay ${rupees(s.total_paise)} by UPI (simulated)` : "Pay unlocks when both approve"}
            </button>
          )}

          {s.status === "paid" && (
            <div className="paid-receipt rounded-[1.6rem] border-2 border-ok/40 bg-ok/5 p-5" data-testid="paid-receipt">
              <p className="label !text-ok">Paid · simulated UPI</p>
              <p className="mt-1 font-display text-3xl">{rupees(s.total_paise)}</p>
              <p className="mt-1 font-mono text-lg" data-testid="upi-ref">{s.upi_ref}</p>
              <p className="mt-2 text-sm text-muted">No money moved: this is a demo reference. {kName} has been told by voice.</p>
            </div>
          )}
          {s.status === "rejected" && (
            <p className="card p-4 text-muted">One side did not agree. Talk it through (or ask a JanAI Café operator), then draft again from the order card.</p>
          )}
        </section>
      </div>
    </div>
  );
}
