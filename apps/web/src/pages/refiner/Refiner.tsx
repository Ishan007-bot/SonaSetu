// Refiner page (plan.md screen 6; build.md 8 route /refiner; M10).
// 1. Pick a ready slip or photograph one -> 2. OCR (gold scan line) and the Lyzr Slip Reader fill the fields, each
// marked with where it came from; anything that fails build.md 6.3's checks is highlighted on its field -> 3. the
// karigar and period, and the split it would make, live -> 4. confirm: the plan rows fly into place (GSAP Flip) and
// the recovered gold pours onto each order (Pour.tsx). Vanta WAVES behind the header: the melt at the refinery.
import { useGSAP } from "@gsap/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import gsap from "gsap";
import { Flip } from "gsap/Flip";
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import AnimatedList from "../../components/bits/AnimatedList";
import ClickSpark from "../../components/bits/ClickSpark";
import DecryptedText from "../../components/bits/DecryptedText";
import GlareHover from "../../components/bits/GlareHover";
import ShinyText from "../../components/bits/ShinyText";
import StarBorder from "../../components/bits/StarBorder";
import { Mark, Wordmark } from "../../components/AppShell";
import { Icon } from "../../components/Icon";
import {
  HttpError, refiner, type Lot, type LotBody, type LotPlan, type SlipField, type SlipFields, type SlipProblem, type SlipRead,
} from "../../lib/api";
import { mgToGrams } from "../../lib/gold";
import { useDesktop } from "../../lib/media";
import { VantaBg } from "../../motion/VantaFog";
import { MODE_CHIP } from "../receive/Wastage";
import { Pour } from "./Pour";
import { lineFor, SlipScan } from "./SlipScan";

gsap.registerPlugin(Flip);

type Phase = "pick" | "reading" | "check" | "done";
const FIELD_ROWS: { k: SlipField; label: string; type: "text" | "date" | "number"; step?: string }[] = [
  { k: "refiner_name", label: "Refiner", type: "text" },
  { k: "lot_no", label: "Lot number", type: "text" },
  { k: "date", label: "Slip date", type: "date" },
  { k: "customer_name", label: "Customer (karigar)", type: "text" },
  { k: "gross_weight_g", label: "Gross weight (g)", type: "number", step: "0.001" },
  { k: "fineness_ppt", label: "Fineness (/1000)", type: "number", step: "0.1" },
  { k: "fine_weight_g", label: "Fine gold recovered (g)", type: "number", step: "0.001" },
  { k: "period_start", label: "Period from", type: "date" },
  { k: "period_end", label: "Period to", type: "date" },
];
const CHECKS: { field: SlipField[]; label: string }[] = [
  { field: ["fine_weight_g", "gross_weight_g", "fineness_ppt"], label: "fine ≈ gross × fineness ÷ 1000, within 0.5%" },
  { field: ["date", "period_start"], label: "slip date inside the lot period" },
  { field: ["lot_no", "refiner_name"], label: "lot number not used before" },
];

function useDebounced<T>(v: T, ms = 350): T {
  const [d, setD] = useState(v);
  useEffect(() => { const t = setTimeout(() => setD(v), ms); return () => clearTimeout(t); }, [v, ms]);
  return d;
}

function SourceChip({ s }: { s: "agent" | "rules" | "edited" | null }) {
  if (!s) return <span className="chip !py-0.5 bg-bad/10 text-xs text-bad">not found</span>;
  const look = { agent: "bg-gold/15 text-gold-deep", rules: "bg-line text-muted", edited: "bg-ink text-cream" }[s];
  return <span className={`chip !py-0.5 text-xs ${look}`}>{s === "agent" ? "Slip Reader" : s === "rules" ? "rule reader" : "edited"}</span>;
}

function Picker({ onPick }: { onPick: (src: { photo: Blob; url: string } | { sample_id: string; url: string }) => void }) {
  const samples = useQuery({ queryKey: ["refiner-samples"], queryFn: refiner.samples });
  const box = useRef<HTMLDivElement>(null);
  useGSAP(() => {
    gsap.fromTo(".pick-card", { autoAlpha: 0, y: 30, rotate: -2 }, { autoAlpha: 1, y: 0, rotate: 0, stagger: 0.1, duration: 0.7, ease: "back.out(1.6)" });
  }, { scope: box, dependencies: [samples.data?.length] });
  return (
    <div ref={box} className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {(samples.data ?? []).map((s) => (
        <button key={s.id} className="pick-card text-left" onClick={() => onPick({ sample_id: s.id, url: s.image_url })} data-testid={`sample-${s.id}`}>
          <GlareHover width="100%" height="auto" background="#fff" borderRadius="1.4rem" borderColor="#E4D9C3" glareColor="#F1D9A6" glareOpacity={0.5}>
            <div className="grid w-full gap-3 p-3">
              <div className="h-44 overflow-hidden rounded-xl bg-ink"><img src={s.image_url} alt="" className="h-full w-full object-cover object-top" /></div>
              <div className="px-1 pb-1">
                <p className="font-semibold">{s.title}</p>
                <p className="text-sm text-muted">{s.note}</p>
              </div>
            </div>
          </GlareHover>
        </button>
      ))}
      <label className="pick-card flex min-h-56 cursor-pointer flex-col items-center justify-center gap-2 rounded-[1.4rem] border-2 border-dashed border-gold/50 bg-gold/5 p-6 text-center hover:bg-gold/10" data-testid="slip-upload">
        <Icon name="camera" className="size-9 text-gold-deep" />
        <span className="font-semibold">Photograph a slip</span>
        <span className="text-sm text-muted">or choose a photo of an assay / recovery slip</span>
        <input type="file" accept="image/*" capture="environment" className="sr-only" data-testid="slip-input"
          onChange={(e) => { const f = e.target.files?.[0]; if (f) onPick({ photo: f, url: URL.createObjectURL(f) }); }} />
      </label>
    </div>
  );
}

function PlanList({ plan }: { plan: LotPlan }) {
  return (
    <div className="grid gap-2" data-testid="plan">
      {plan.orders.length === 0 && <p className="text-sm text-muted">No returned orders for this karigar in the period: everything would stay unattributed.</p>}
      {plan.orders.map((o) => (
        <div key={o.code} data-flip-id={`lot-${o.code}`} className="lot-order flex items-center gap-3 rounded-xl border border-line bg-white/80 px-3 py-2">
          <span className="min-w-0 flex-1">
            <span className="block font-semibold">{o.code} <span className="font-normal text-muted">· {o.shop_name.replace(" (demo)", "")}</span></span>
            <span className="block text-xs text-muted">{o.process.replace("_", " ")} · loss {mgToGrams(o.observed_loss_mg)} g of {mgToGrams(o.issued_mg)} g</span>
          </span>
          <span className="text-right">
            <span className="block font-mono text-sm text-gold-deep">+{mgToGrams(o.share_mg)} g</span>
            <span className="block text-xs text-muted">{(o.unexplained_before_ppt / 10).toFixed(1)}% → <b className="text-ink">{(o.unexplained_after_ppt / 10).toFixed(1)}%</b></span>
          </span>
        </div>
      ))}
      <div className="flex items-center justify-between rounded-xl border border-dashed border-line px-3 py-2 text-sm">
        <span className="text-muted">Unattributed</span><span className="font-mono">{mgToGrams(plan.unattributed_mg)} g</span>
      </div>
      <p className={`font-mono text-xs ${plan.sums_exact ? "text-ok" : "text-bad"}`}>
        {mgToGrams(plan.allocated_mg)} + {mgToGrams(plan.unattributed_mg)} = {mgToGrams(plan.recovered_mg)} g {plan.sums_exact ? "✓" : "✗"}
      </p>
    </div>
  );
}

export default function Refiner() {
  const desktop = useDesktop();
  const qc = useQueryClient();
  const [phase, setPhase] = useState<Phase>("pick");
  const [img, setImg] = useState<string | null>(null);
  const [read, setRead] = useState<SlipRead | null>(null);
  const [fields, setFields] = useState<SlipFields | null>(null);
  const [edited, setEdited] = useState<Set<SlipField>>(new Set());
  const [karigarId, setKarigarId] = useState("");
  const [offG, setOffG] = useState("0");
  const [focus, setFocus] = useState<SlipField | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [lot, setLot] = useState<Lot | null>(null);
  const [clientUuid, setClientUuid] = useState(() => crypto.randomUUID());
  const flipState = useRef<Flip.FlipState | null>(null);
  const work = useRef<HTMLElement>(null);
  const karigars = useQuery({ queryKey: ["refiner-karigars"], queryFn: refiner.karigars, staleTime: 60_000 });
  const lots = useQuery({ queryKey: ["refiner-lots", lot?.id], queryFn: refiner.lots });
  const samples = useQuery({ queryKey: ["refiner-samples"], queryFn: refiner.samples });

  const pick = async (src: { photo: Blob; url: string } | { sample_id: string; url: string }) => {
    setImg(src.url); setPhase("reading"); setError(null); setLot(null); setEdited(new Set()); setClientUuid(crypto.randomUUID());
    try {
      const r = await refiner.read("photo" in src ? { photo: src.photo } : { sample_id: src.sample_id });
      setRead(r); setFields(r.fields); setImg(r.image_url);
      setKarigarId(r.karigar?.id ?? "");
      const s = "sample_id" in src ? samples.data?.find((x) => x.id === src.sample_id) : undefined;
      setOffG(s ? mgToGrams(s.declared_off_platform_mg) : "0");
      setPhase("check");
    } catch (e) {
      setError(e instanceof HttpError ? e.message : "The slip could not be read. Check the connection and try again.");
      setPhase("pick");
    }
  };

  const offMg = /^\d+(\.\d{1,3})?$/.test(offG) ? Math.round(parseFloat(offG) * 1000) : NaN;
  const body: LotBody | null = fields && karigarId && fields.period_start && fields.period_end && !Number.isNaN(offMg)
    ? { karigar_id: karigarId, period_start: fields.period_start, period_end: fields.period_end, fields,
        declared_off_platform_mg: offMg, photo_id: read?.photo_id, client_uuid: clientUuid, run_id: read?.run_id }
    : null;
  const debounced = useDebounced(body);
  const plan = useQuery({ queryKey: ["refiner-plan", JSON.stringify(debounced)], queryFn: () => refiner.plan(debounced!),
    enabled: phase === "check" && !!debounced, placeholderData: (p) => p });
  const problems: SlipProblem[] = plan.data?.problems ?? read?.problems ?? [];
  const bad = useMemo(() => new Set(problems.map((p) => p.field)), [problems]);
  const missingPeriod = !!fields && (!fields.period_start || !fields.period_end);

  const confirm = useMutation({
    mutationFn: () => refiner.confirm(body!),
    onMutate: () => { flipState.current = Flip.getState(".lot-order"); },
    onSuccess: (l) => { setLot(l); setPhase("done"); qc.invalidateQueries({ queryKey: ["refiner-lots"] }); },
    onError: (e) => setError(e instanceof HttpError ? e.message : "Could not confirm. Check the connection."),
  });
  useEffect(() => {
    if (phase === "reading" || phase === "done") work.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [phase]);
  useLayoutEffect(() => {
    if (phase !== "done" || !flipState.current) return;
    Flip.from(flipState.current, { targets: ".lot-order", duration: 0.9, ease: "power3.inOut", absolute: true, scale: true,
      onEnter: (els) => gsap.fromTo(els, { autoAlpha: 0, y: 20 }, { autoAlpha: 1, y: 0, duration: 0.6 }) });
    flipState.current = null;
  }, [phase]);

  const set = (k: SlipField, v: string, type: string) => {
    setFields((f) => f && ({ ...f, [k]: v === "" ? null : type === "number" ? Number(v) : v }));
    setEdited((s) => new Set(s).add(k));
  };
  const restart = () => { setPhase("pick"); setRead(null); setFields(null); setImg(null); setLot(null); setError(null); };
  const focusLine = read && fields && focus ? lineFor(read.lines, focus, fields) : -1;

  return (
    <div className="min-h-dvh bg-paper text-ink">
      <VantaBg kind="waves" className="relative overflow-hidden text-cream">
        <div className="relative mx-auto flex max-w-6xl flex-col gap-6 px-5 pb-10 pt-6 lg:px-8">
          <header className="flex items-center justify-between gap-3">
            <Link to="/login" className="flex items-center gap-2.5"><Mark className="size-9" /><Wordmark size="text-xl" /></Link>
            <span className="chip bg-white/10 text-cream/85 backdrop-blur"><Icon name="flame" className="size-4 text-gold" /> Refiner</span>
          </header>
          <div className="max-w-3xl">
            <p className="label !text-gold-soft/80">Sweepings lot</p>
            <h1 className="mt-2 text-4xl leading-tight text-cream lg:text-6xl">
              <DecryptedText text="Where did the lost gold go?" speed={30} maxIterations={10} sequential animateOn="view"
                className="text-cream" encryptedClassName="text-gold/60" />
            </h1>
            <p className="mt-3 max-w-2xl text-cream/75 lg:text-lg">
              Upload the refiner's slip for a karigar's sweepings. SonaSetu reads it, checks the arithmetic, and shares the
              recovered gold back across every order he worked on in that period, at every jeweller, in proportion to the
              gold each order put through his workshop.
            </p>
          </div>
        </div>
      </VantaBg>

      <main ref={work} className="mx-auto grid max-w-6xl scroll-mt-4 gap-8 px-5 py-8 lg:px-8">
        {error && <p className="card border-bad/40 p-4 text-bad" role="alert" data-testid="refiner-error">{error}</p>}

        {phase === "pick" && (
          <section className="grid gap-4">
            <h2 className="text-2xl">1 · The slip</h2>
            <Picker onPick={pick} />
          </section>
        )}

        {(phase === "reading" || phase === "check") && img && (
          <section className="grid items-start gap-8 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
            <div className={`grid gap-3 ${desktop ? "sticky top-6" : ""}`}>
              <SlipScan src={img} lines={read?.lines ?? []} reading={phase === "reading"} focus={focusLine} />
              {phase === "reading" ? (
                <p className="text-center text-muted"><ShinyText text="Reading the slip: OCR, then the Slip Reader agent…" speed={2.2} /></p>
              ) : read && (
                <p className="flex flex-wrap items-center gap-2 text-sm text-muted">
                  <span className={`chip !py-0.5 text-xs ${MODE_CHIP[read.mode]}`}>{read.mode === "live" ? "Lyzr live" : read.mode}</span>
                  {read.ocr_ms ? `OCR ${(read.ocr_ms / 1000).toFixed(1)} s` : "OCR read before"} · {read.lines.length} lines{read.guard.length ? ` · guard replaced ${read.guard.length}` : ""}
                </p>
              )}
            </div>

            {phase === "check" && fields && (
              <div className="grid gap-6">
                <div className="grid gap-3">
                  <h2 className="text-2xl">2 · What the slip says</h2>
                  <div className="grid gap-3 sm:grid-cols-2" data-testid="slip-fields">
                    {FIELD_ROWS.map(({ k, label, type, step }) => {
                      const p = problems.find((x) => x.field === k);
                      const v = fields[k];
                      return (
                        <label key={k} className={`grid gap-1 rounded-2xl border bg-white/80 p-3 ${p ? "border-warn ring-2 ring-warn/25" : "border-line"} ${k === "fine_weight_g" ? "sm:col-span-2" : ""}`}
                          data-testid={`field-${k}`} data-bad={!!p}>
                          <span className="flex items-center justify-between gap-2 text-sm text-muted">{label}
                            <SourceChip s={edited.has(k) ? "edited" : read?.source[k] ?? null} /></span>
                          <input type={type} step={step} value={v ?? ""} onFocus={() => setFocus(k)} onBlur={() => setFocus(null)}
                            onChange={(e) => set(k, e.target.value, type)}
                            className={`h-11 w-full min-w-0 rounded-xl border border-line bg-white px-3 outline-none focus:border-gold ${type === "number" ? "font-display text-xl num" : ""} ${k === "fine_weight_g" ? "!text-3xl !h-14" : ""}`} />
                          {p && <span className="text-sm text-warn">{p.problem}</span>}
                        </label>
                      );
                    })}
                  </div>
                  <ul className="grid gap-1.5 text-sm" data-testid="checks">
                    {CHECKS.map((c) => {
                      const fail = c.field.some((f) => bad.has(f));
                      return (
                        <li key={c.label} data-ok={!fail} className={`flex items-center gap-2 ${fail ? "text-warn" : "text-ok"}`}>
                          <Icon name={fail ? "alert" : "check"} className="size-4" />{c.label}
                        </li>
                      );
                    })}
                  </ul>
                </div>

                <div className="grid gap-3">
                  <h2 className="text-2xl">3 · Whose sweepings, and the split</h2>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <label className="grid min-w-0 gap-1 rounded-2xl border border-line bg-white/80 p-3">
                      <span className="text-sm text-muted">Karigar {read?.karigar ? <span className="chip !py-0.5 ml-1 bg-ok/10 text-xs text-ok">matched from the slip</span> : null}</span>
                      <select value={karigarId} onChange={(e) => setKarigarId(e.target.value)} data-testid="karigar-select"
                        className="h-11 w-full min-w-0 rounded-xl border border-line bg-white px-3 outline-none focus:border-gold">
                        <option value="">Choose…</option>
                        {(karigars.data ?? []).map((k) => <option key={k.id} value={k.id}>{(k.name ?? "Karigar").replace(" (demo)", "")} · {k.shops} shop{k.shops === 1 ? "" : "s"}</option>)}
                      </select>
                    </label>
                    <label className="grid min-w-0 gap-1 rounded-2xl border border-line bg-white/80 p-3">
                      <span className="text-sm text-muted">Gold he worked outside SonaSetu (declared, g fine)</span>
                      <input value={offG} onChange={(e) => setOffG(e.target.value.trim())} inputMode="decimal" data-testid="off-platform"
                        className={`h-11 w-full min-w-0 rounded-xl border bg-white px-3 font-display text-xl num outline-none focus:border-gold ${Number.isNaN(offMg) ? "border-bad" : "border-line"}`} />
                    </label>
                  </div>
                  {missingPeriod && <p className="text-sm text-warn">Fill in the lot period to see the split.</p>}
                  {plan.data && <PlanList plan={plan.data} />}
                </div>

                <ClickSpark sparkColor="#D9A441" sparkCount={12} sparkRadius={26}>
                  <StarBorder as="button" color="#D9A441" theme="dark" radius={999} thickness={1.5} className="w-full"
                    onClick={() => confirm.mutate()} disabled={!body || problems.length > 0 || confirm.isPending || !plan.data}
                    data-testid="confirm-lot">
                    <span className="flex h-12 items-center justify-center gap-2 text-lg font-semibold">
                      <Icon name="lock" className="size-5 text-gold" />
                      {confirm.isPending ? "Sealing…" : problems.length ? "Fix the highlighted fields first" : "Confirm and share it out"}
                    </span>
                  </StarBorder>
                </ClickSpark>
                <button className="btn-ghost h-11" onClick={restart}>Choose another slip</button>
              </div>
            )}
          </section>
        )}

        {phase === "done" && lot && (
          <section className="grid gap-5">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <p className="label">4 · Shared out and sealed</p>
                <h2 className="text-3xl">The recovered gold went home</h2>
              </div>
              <button className="btn-ghost h-11 px-5" onClick={restart} data-testid="read-another">Read another slip</button>
            </div>
            <Pour lot={lot} />
          </section>
        )}

        <section className="grid gap-3">
          <h2 className="text-2xl">Recent lots</h2>
          {(lots.data ?? []).length === 0 ? (
            <p className="card p-5 text-muted">No lot confirmed yet.</p>
          ) : (
            <AnimatedList key={(lots.data ?? []).map((l) => l.id).join()} items={(lots.data ?? []).map((l) => ({ id: l.id, title: l.lot_no }))}
              renderItem={(_, i) => { const l = lots.data![i]; return (
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 py-1" data-testid="lot-row">
                  <span className="font-semibold">{l.refiner_name} · {l.lot_no}</span>
                  <span className="text-sm text-muted">{l.karigar_name?.replace(" (demo)", "")} · {l.orders.length} orders · {l.shops.length} shop{l.shops.length === 1 ? "" : "s"}</span>
                  <span className="ml-auto font-mono text-sm">{mgToGrams(l.recovered_mg)} g · unattributed {mgToGrams(l.unattributed_mg)} g</span>
                </div>); }}
              theme="light" accentColor="#D9A441" animation="slide" stagger={0.05} showGradients={false} frame={false}
              width="100%" maxHeight="none" gap={10} enableArrowNavigation={false}
              itemClassName="!rounded-[1.1rem] !border !border-line !bg-white/80 !px-4 !py-3 [&>[aria-hidden]]:hidden" />
          )}
        </section>
      </main>
    </div>
  );
}
