// Issue gold (plan.md screen 2): order -> camera with QR check -> reading -> seal.
// Works in airplane mode: everything is saved to the outbox and synced later (M4 acceptance).
import { useQuery } from "@tanstack/react-query";
import { useCallback, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import Stepper, { Step } from "../../components/bits/Stepper";
import { Icon } from "../../components/Icon";
import { daysLeft } from "../../components/OrderTile";
import { api, type Order } from "../../lib/api";
import { fineMg, gramsToMg, mgToGrams } from "../../lib/gold";
import { cleanName, useKarigars, useOnline, useOutbox } from "../../lib/hooks";
import { enqueue, processOutbox, requestBackgroundSync } from "../../lib/outbox";
import { useDesktop } from "../../lib/media";
import { useSession } from "../../lib/session";
import { LiveReceipt } from "./LiveReceipt";
import { CameraCapture, type Capture } from "./CameraCapture";
import { ReadingStep, type ReadingChoice } from "./ReadingStep";
import { SealButton, SealReceipt, SealSummary } from "./SealStep";

const STEPPER_STYLE = {
  "--stepper-solid": "#1C1812", "--stepper-solid-ink": "#D9A441", "--stepper-ink": "#1C1812",
  "--stepper-muted": "rgba(28,24,18,.55)", "--stepper-frame": "rgba(255,255,255,.6)",
  "--stepper-well": "rgba(28,24,18,.05)", "--stepper-tile": "linear-gradient(180deg,#fff 0%,#faf6ee 100%)",
} as React.CSSProperties;

const STEP_NAMES = ["Choose the order", "Photo of the scale", "Check the reading", "Seal into the ledger"];

export default function IssueGold() {
  const session = useSession()!;
  const online = useOnline();
  const [params, setParams] = useSearchParams();
  const orders = useQuery({ queryKey: ["orders", session.shopId], queryFn: () => api.orders(session.shopId) });
  const { byId } = useKarigars(session.shopId);
  const outbox = useOutbox(session.shopId);

  const [step, setStep] = useState(1);
  const [code, setCode] = useState<string | null>(params.get("order"));
  const [capture, setCapture] = useState<Capture | null>(null);
  const [reading, setReading] = useState<ReadingChoice | null>(null);
  const [sealedId, setSealedId] = useState<string | null>(null);
  const desktop = useDesktop();

  // orders that can be issued: drafts with no issue waiting in this phone's outbox
  const taken = new Set(outbox.filter((i) => i.status !== "failed").map((i) => i.order_code));
  const drafts = useMemo(() => (orders.data ?? []).filter((o) => o.status === "draft" && !taken.has(o.code)),
    [orders.data, outbox]); // eslint-disable-line react-hooks/exhaustive-deps
  const order: Order | undefined = (orders.data ?? []).find((o) => o.code === code);
  const karigar = order ? byId.get(order.karigar_id) : undefined;

  const restart = useCallback(() => {
    setStep(1); setCode(null); setCapture(null); setReading(null); setSealedId(null); setParams({});
  }, [setParams]);

  const seal = async () => {
    if (!order || !capture || !reading) return;
    const id = crypto.randomUUID();
    const gross = gramsToMg(reading.reading);
    await enqueue({
      id, kind: "issue", shop_id: session.shopId, order_code: order.code,
      label: `${order.code} · ${order.design ?? order.process} · ${cleanName(karigar?.name)}`,
      client_created_at: new Date().toISOString(), reading: reading.reading, gross_mg: gross,
      purity_ppt: reading.purity, fine_mg: fineMg(gross, reading.purity), qr_token_seen: capture.qr,
      // read online: the server already has the photo; offline: keep it to upload later
      photo: reading.read ? null : capture.blob, photo_id: reading.read?.photo_id ?? null,
      read: reading.read, box: capture.box, captured_at: capture.capturedAt,
    });
    setSealedId(id);
    setStep(5);
    if (navigator.onLine) void processOutbox();
    void requestBackgroundSync();
  };

  if (sealedId && step === 5) return <div className="mx-auto w-full max-w-xl"><SealReceipt id={sealedId} onAnother={restart} /></div>;

  const gross = reading ? gramsToMg(reading.reading) : 0;
  return (
    <div className="grid items-start gap-8 lg:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
    <div className="grid min-w-0 grid-cols-1 gap-4">
      <div className="flex items-end justify-between">
        <h1 className="text-3xl">Issue gold</h1>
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
            {!orders.isLoading && drafts.length === 0 && (
              <p className="card p-5 text-muted">No draft orders to issue. New orders are created by the Order Agent (M7).</p>
            )}
            {drafts.map((o) => {
              const k = byId.get(o.karigar_id);
              const due = daysLeft(o.due_date);
              const on = o.code === code;
              return (
                <button key={o.code} data-testid={`pick-${o.code}`} aria-pressed={on}
                  onClick={() => { setCode(o.code); setParams({ order: o.code }); }}
                  className={`flex items-center gap-3 rounded-[1.25rem] border p-4 text-left transition-all ${on ? "border-ink bg-ink text-cream shadow-xl" : "border-line bg-white/70"}`}>
                  <span className={`grid size-12 place-items-center rounded-2xl font-display font-semibold ${on ? "bg-gold text-ink" : "bg-ink text-gold"}`}>
                    {o.code.split("-")[1]}
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block font-semibold">{o.code} · {o.design}</span>
                    <span className={`block text-sm ${on ? "text-cream/70" : "text-muted"}`}>
                      {cleanName(k?.name)} · {o.process.replace("_", " ")}{due ? ` · ${due.label}` : ""}
                    </span>
                  </span>
                  {on && <Icon name="check" className="size-6 text-gold" />}
                </button>
              );
            })}
            <button className="btn-ink mt-2 h-14 text-lg" disabled={!order} onClick={() => setStep(2)} data-testid="order-next">
              Next: photo of the scale <Icon name="arrow" />
            </button>
          </div>
        </Step>

        <Step>
          <div className="grid gap-3 pt-2">
            {order && (
              <p className="text-muted">Put the gold for <b className="text-ink">{order.code}</b> on the scale, with its order card beside the pan.</p>
            )}
            {step === 2 && order && (
              <CameraCapture expectedQr={order.qr_token}
                onCapture={(c) => { setCapture(c); setReading(null); setStep(3); }} />
            )}
          </div>
        </Step>

        <Step>
          <div className="pt-2">
            {step === 3 && capture && (
              <ReadingStep capture={capture} online={online} onDone={(r) => { setReading(r); setStep(4); }} />
            )}
          </div>
        </Step>

        <Step>
          <div className="grid gap-4 pt-2">
            {order && reading && capture && (
              <>
                <SealSummary rows={[
                  ["Order", `${order.code} · ${order.design ?? ""}`],
                  ["Karigar", cleanName(karigar?.name)],
                  ["Gross weight", `${mgToGrams(gross)} g`],
                  ["Purity (declared)", `${reading.purity}`],
                  ["Fine gold", `${mgToGrams(fineMg(gross, reading.purity))} g`],
                  ["Order card", capture.qr === order.qr_token ? "seen in photo ✓" : capture.qr ? "different card ⚠" : "not in photo ⚠"],
                  ["Reading", reading.read?.agreed && reading.read.reading_g === reading.reading ? "both readers agree" : "typed by you"],
                ]} />
                {capture.qr !== order.qr_token && (
                  <p className="flex gap-2 text-sm text-warn"><Icon name="alert" className="size-5 shrink-0" />
                    The entry will be flagged for review. You can retake the photo with the order card in view.</p>
                )}
                <SealButton onSeal={seal} />
                <button className="btn-ghost h-12" onClick={() => setStep(2)}>Retake photo</button>
                {!online && <p className="text-center text-sm text-muted">Offline: it is saved on this phone and sealed when you are back online.</p>}
              </>
            )}
          </div>
        </Step>
      </Stepper>
    </div>
    {desktop && <LiveReceipt step={step} order={order} karigar={karigar} capture={capture} reading={reading} online={online} />}
    </div>
  );
}
