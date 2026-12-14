// Receive return (plan.md screen 4; build.md 8 route /j/orders/:code/return; M9).
// Weigh the finished piece (camera + both readers, or typed) and any scrap -> instant mass balance -> the usual
// range gauge -> the Wastage Explainer's words. Like Issue gold it goes through the outbox, so it works offline;
// the verdict and the explanation arrive once the server has sealed it.
import { useQuery } from "@tanstack/react-query";
import { useLiveQuery } from "dexie-react-hooks";
import { useCallback, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import DecryptedText from "../../components/bits/DecryptedText";
import ShinyText from "../../components/bits/ShinyText";
import Stepper, { Step } from "../../components/bits/Stepper";
import { Icon } from "../../components/Icon";
import { daysLeft } from "../../components/OrderTile";
import { api, type Balance, type Order, type WastageFlag } from "../../lib/api";
import { db } from "../../lib/db";
import { fineMg, gramsToMg, mgToGrams, PURITIES, READING_RE } from "../../lib/gold";
import { cleanName, useKarigars, useOnline, useOutbox } from "../../lib/hooks";
import { useDesktop } from "../../lib/media";
import { enqueue, processOutbox, requestBackgroundSync } from "../../lib/outbox";
import { useSession } from "../../lib/session";
import { CameraCapture, type Capture } from "../issue/CameraCapture";
import { ReadingStep, type ReadingChoice } from "../issue/ReadingStep";
import { groupHash, SealButton, SealSummary } from "../issue/SealStep";
import { Explanation, MassBalanceBar, VerdictChip, WastageGauge } from "./Wastage";

const STEPPER_STYLE = {
  "--stepper-solid": "#1C1812", "--stepper-solid-ink": "#D9A441", "--stepper-ink": "#1C1812",
  "--stepper-muted": "rgba(28,24,18,.55)", "--stepper-frame": "rgba(255,255,255,.6)",
  "--stepper-well": "rgba(28,24,18,.05)", "--stepper-tile": "linear-gradient(180deg,#fff 0%,#faf6ee 100%)",
} as React.CSSProperties;
const STEP_NAMES = ["Choose the order", "Photo of the piece", "Check the reading", "Scrap, then seal"];

/** What the balance will be if sealed now, worked out on the phone (the server recomputes on arrival). */
function previewBalance(issued: number, pieceFine: number, scrapFine: number): Balance {
  const loss = issued - pieceFine - scrapFine;
  return { issued, piece: pieceFine, scrap: scrapFine, recovered: 0, observed_loss: loss, unexplained: loss,
           wastage_ppt: issued ? Math.round((1000 * loss) / issued) : 0, unexplained_ppt: issued ? Math.round((1000 * loss) / issued) : 0 };
}

function Preview({ code, pieceFine, scrapFine }: { code: string; pieceFine: number; scrapFine: number }) {
  const detail = useQuery({ queryKey: ["order", code], queryFn: () => api.order(code) });
  const w = useQuery({ queryKey: ["assessment", code], queryFn: () => api.assessment(code), staleTime: 5 * 60_000 });
  const issued = detail.data?.balance.issued ?? 0;
  if (!issued || !pieceFine) return null;
  const b = previewBalance(issued, pieceFine, scrapFine);
  const a = w.data?.assessment;
  const flags: WastageFlag[] = [];
  if (a?.range && b.wastage_ppt > a.range.high_ppt) flags.push("outside_usual_range");
  else if (a?.allowance_ppt != null && b.wastage_ppt > a.allowance_ppt) flags.push("above_allowance");
  return (
    <div className="grid gap-4 rounded-[1.4rem] border border-line bg-white/80 p-5" data-testid="return-preview">
      <MassBalanceBar b={b} preview />
      <WastageGauge ppt={Math.max(0, b.wastage_ppt)} range={a?.range ?? null} allowance={a?.allowance_ppt ?? null} flags={flags} />
      <div className="flex justify-center"><VerdictChip a={{ flags, returned: true }} /></div>
    </div>
  );
}

/** After sealing: follows the outbox item; once the server has it, the verdict and the explanation. */
function ReturnReceipt({ id, code, onAnother }: { id: string; code: string; onAnother: () => void }) {
  const item = useLiveQuery(() => db.outbox.get(id), [id]);
  if (!item) return null;
  const r = item.result;
  const synced = item.status === "synced" && r?.assessment;
  return (
    <div className="grid gap-5" data-testid="return-receipt" data-status={item.status}>
      <div className="relative overflow-hidden rounded-[1.6rem] bg-ink p-6 text-cream">
        <div aria-hidden className="absolute -right-16 -top-16 size-56 rounded-full bg-gold/20 blur-3xl" />
        <p className="label !text-gold-soft/70">{synced ? "Sealed into the ledger" : item.status === "failed" ? "Needs attention" : "Saved on this phone"}</p>
        <h2 className="mt-1 text-3xl text-gold">{code} is back</h2>
        <p className="mt-1 text-cream/70">{item.label}</p>
        {synced && r ? (
          <div className="mt-4 grid gap-1 font-mono text-xs text-cream/75" data-testid="return-hash">
            <span>entry #{r.seq}</span>
            <DecryptedText text={groupHash(r.hash)} speed={28} maxIterations={14} sequential revealDirection="start"
              animateOn="view" className="text-gold-soft" encryptedClassName="text-cream/40" />
            {r.challan && (
              <a href={api.pdfUrl(r.challan.id)} target="_blank" rel="noreferrer" className="mt-2 inline-flex w-fit items-center gap-2 rounded-full bg-white/10 px-3 py-1.5 font-sans text-sm text-cream hover:bg-white/20">
                <Icon name="doc" className="size-4 text-gold" /> Return challan {r.challan.number}
              </a>
            )}
          </div>
        ) : item.status === "failed" ? (
          <p className="mt-3 text-sm text-[#ffcf86]">{item.last_error}</p>
        ) : (
          <p className="mt-3 text-sm"><ShinyText text="Waiting for the connection: it seals itself when you are back online." speed={3} /></p>
        )}
      </div>
      {synced && r?.assessment ? (
        <>
          <div className="flex justify-center"><VerdictChip a={r.assessment} /></div>
          <div className="grid gap-5 lg:grid-cols-2">
            <div className="card p-5"><MassBalanceBar b={r.assessment.balance} /></div>
            <div className="card p-5">
              <WastageGauge ppt={Math.max(0, r.assessment.balance.wastage_ppt)} range={r.assessment.range}
                allowance={r.assessment.allowance_ppt} flags={r.assessment.flags} />
            </div>
          </div>
          <Explanation code={code} version={r.seq} />
        </>
      ) : null}
      <div className="flex flex-wrap gap-3">
        <Link to={`/j/orders/${code}`} className="btn-ink h-12 px-6">Open {code}</Link>
        <button className="btn-ghost h-12 px-6" onClick={onAnother}>Receive another</button>
      </div>
    </div>
  );
}

export default function ReceiveReturn() {
  const session = useSession()!;
  const online = useOnline();
  const desktop = useDesktop();
  const navigate = useNavigate();
  const { code: routeCode } = useParams();
  const orders = useQuery({ queryKey: ["orders", session.shopId], queryFn: () => api.orders(session.shopId) });
  const { byId } = useKarigars(session.shopId);
  const outbox = useOutbox(session.shopId);

  const [step, setStep] = useState(routeCode ? 2 : 1);
  const [code, setCode] = useState<string | null>(routeCode ?? null);
  const [capture, setCapture] = useState<Capture | null>(null);
  const [reading, setReading] = useState<ReadingChoice | null>(null);
  const [scrap, setScrap] = useState("");
  const [sealedId, setSealedId] = useState<string | null>(null);

  const taken = new Set(outbox.filter((i) => i.kind === "return" && i.status !== "failed").map((i) => i.order_code));
  const out = useMemo(() => (orders.data ?? []).filter((o) => (o.status === "issued" || o.status === "in_progress") && !taken.has(o.code)),
    [orders.data, outbox]); // eslint-disable-line react-hooks/exhaustive-deps
  const order: Order | undefined = (orders.data ?? []).find((o) => o.code === code);
  const karigar = order ? byId.get(order.karigar_id) : undefined;

  const restart = useCallback(() => {
    setStep(1); setCode(null); setCapture(null); setReading(null); setScrap(""); setSealedId(null);
    navigate("/j/return", { replace: true });
  }, [navigate]);

  const scrapOk = scrap === "" || READING_RE.test(scrap);
  const pieceGross = reading ? gramsToMg(reading.reading) : 0;
  const pieceFine = reading ? fineMg(pieceGross, reading.purity) : 0;
  const scrapGross = scrap && scrapOk ? gramsToMg(scrap) : 0;
  const scrapFine = reading && scrapGross ? fineMg(scrapGross, reading.purity) : 0;

  const seal = async () => {
    if (!order || !capture || !reading || !scrapOk) return;
    const id = crypto.randomUUID();
    await enqueue({
      id, kind: "return", shop_id: session.shopId, order_code: order.code,
      label: `${order.code} · ${order.design ?? order.process} · ${cleanName(karigar?.name)}`,
      client_created_at: new Date().toISOString(), reading: reading.reading, gross_mg: pieceGross,
      purity_ppt: reading.purity, fine_mg: pieceFine, qr_token_seen: capture.qr,
      photo: reading.read ? null : capture.blob, photo_id: reading.read?.photo_id ?? null,
      read: reading.read, box: capture.box, captured_at: capture.capturedAt,
      scrap: scrapGross ? { gross_mg: scrapGross, purity_ppt: reading.purity, reading: scrap } : null,
    });
    setSealedId(id);
    setStep(5);
    if (navigator.onLine) void processOutbox();
    void requestBackgroundSync();
  };

  if (sealedId && order) return <div className="mx-auto w-full max-w-4xl"><ReturnReceipt id={sealedId} code={order.code} onAnother={restart} /></div>;

  const preview = order && reading ? <Preview code={order.code} pieceFine={pieceFine} scrapFine={scrapFine} /> : null;
  return (
    <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)]">
      <div className="grid min-w-0 grid-cols-1 gap-4">
        <div className="flex items-end justify-between">
          <h1 className="text-3xl">Receive return</h1>
          {!online && <span className="chip bg-ink text-cream" data-testid="offline-badge"><Icon name="cloud-off" className="size-4" /> Offline</span>}
        </div>
        <p className="-mb-1 text-muted" aria-live="polite">
          Step {Math.min(step, 4)} of 4 · <b className="text-ink">{STEP_NAMES[Math.min(step, 4) - 1]}</b>
        </p>
        <Stepper step={step} onStepChange={setStep} showFooter={false} theme="light" frame={false} width="100%"
          indicator="numbers" transition="slide" linear disableStepIndicators={false} style={STEPPER_STYLE}>
          <Step>
            <div className="grid gap-3 pt-2">
              {orders.isLoading && <p className="text-muted">Loading orders…</p>}
              {!orders.isLoading && out.length === 0 && <p className="card p-5 text-muted">No gold is out with karigars right now.</p>}
              {out.map((o) => {
                const k = byId.get(o.karigar_id);
                const due = daysLeft(o.due_date);
                const on = o.code === code;
                return (
                  <button key={o.code} data-testid={`ret-${o.code}`} aria-pressed={on} onClick={() => setCode(o.code)}
                    className={`flex items-center gap-3 rounded-[1.25rem] border p-4 text-left transition-all ${on ? "border-ink bg-ink text-cream shadow-xl" : "border-line bg-white/70"}`}>
                    <span className={`grid size-12 place-items-center rounded-2xl font-display font-semibold ${on ? "bg-gold text-ink" : "bg-ink text-gold"}`}>{o.code.split("-")[1]}</span>
                    <span className="min-w-0 flex-1">
                      <span className="block font-semibold">{o.code} · {o.design}</span>
                      <span className={`block text-sm ${on ? "text-cream/70" : "text-muted"}`}>{cleanName(k?.name)} · {o.process.replace("_", " ")}{due ? ` · ${due.label}` : ""}</span>
                    </span>
                    {on && <Icon name="check" className="size-6 text-gold" />}
                  </button>
                );
              })}
              <button className="btn-ink mt-2 h-14 text-lg" disabled={!order} onClick={() => setStep(2)} data-testid="ret-next">
                Next: photo of the piece <Icon name="arrow" />
              </button>
            </div>
          </Step>
          <Step>
            <div className="grid gap-3 pt-2">
              {order && <p className="text-muted">Put the finished piece for <b className="text-ink">{order.code}</b> on the scale, with its order card beside the pan.</p>}
              {step === 2 && order && (
                <CameraCapture expectedQr={order.qr_token} onCapture={(c) => { setCapture(c); setReading(null); setStep(3); }} />
              )}
              {step === 2 && !order && !orders.isLoading && <p className="text-bad">Order {code} is not out with a karigar.</p>}
            </div>
          </Step>
          <Step>
            <div className="pt-2">
              {step === 3 && capture && <ReadingStep capture={capture} online={online} onDone={(r) => { setReading(r); setStep(4); }} />}
            </div>
          </Step>
          <Step>
            <div className="grid gap-4 pt-2">
              {order && reading && capture && (
                <>
                  <label className="card grid gap-2 p-5">
                    <span className="font-semibold">Scrap returned with it <span className="font-normal text-muted">(grams, optional)</span></span>
                    <input value={scrap} onChange={(e) => setScrap(e.target.value.trim())} inputMode="decimal" placeholder="0.820"
                      className={`h-14 rounded-2xl border bg-white px-4 font-display text-2xl num outline-none ${scrapOk ? "border-line focus:border-gold" : "border-bad"}`}
                      data-testid="scrap-input" aria-invalid={!scrapOk} />
                    <span className="text-sm text-muted">Filings and cut-offs, weighed on the same scale. Same purity as the piece ({PURITIES.find((p) => p.ppt === reading.purity)?.label ?? reading.purity}).</span>
                  </label>
                  {!desktop && preview}
                  <SealSummary rows={[
                    ["Order", `${order.code} · ${order.design ?? ""}`],
                    ["Karigar", cleanName(karigar?.name)],
                    ["Piece", `${mgToGrams(pieceGross)} g → ${mgToGrams(pieceFine)} g fine`],
                    ["Scrap", scrapGross ? `${mgToGrams(scrapGross)} g → ${mgToGrams(scrapFine)} g fine` : "none"],
                    ["Order card", capture.qr === order.qr_token ? "seen in photo ✓" : capture.qr ? "different card ⚠" : "not in photo ⚠"],
                  ]} />
                  <SealButton onSeal={seal} disabled={!scrapOk} />
                  <button className="btn-ghost h-12" onClick={() => setStep(2)}>Retake photo</button>
                  {!online && <p className="text-center text-sm text-muted">Offline: it is saved on this phone and sealed when you are back online.</p>}
                </>
              )}
            </div>
          </Step>
        </Stepper>
      </div>
      {desktop && (
        <aside className="sticky top-6 grid gap-4">
          <div className="rounded-[1.6rem] bg-ink p-6 text-cream">
            <p className="label !text-gold-soft/70">Live balance</p>
            <h2 className="mt-1 text-3xl text-gold">{order?.code ?? "Pick an order"}</h2>
            <p className="text-cream/65">{order ? `${order.design ?? order.process} · ${cleanName(karigar?.name)}` : "The balance draws itself as you weigh."}</p>
          </div>
          {preview ?? (
            <div className="card p-6 text-muted">
              Weigh the piece and the scrap: the bar shows what came back against what was issued, and the dial shows the
              loss against this karigar's usual range for this kind of work.
            </div>
          )}
        </aside>
      )}
    </div>
  );
}
