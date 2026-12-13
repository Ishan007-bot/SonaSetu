// GST compliance (plan.md screen /j/compliance; build.md 5.6, 5.7, 8.1).
// Every gold movement to or from a karigar already has a Rule 55 delivery challan (made when the
// ledger entry is sealed). This screen lists them for a filing period and previews the ITC-04 rows
// the GSTN offline tool needs, with the CSV/zip export.
//
// Motion, and what it means here:
//  - Vanta WAVES behind the period hero: gold flowing out to karigars and back.
//  - GSAP bars: sent vs returned vs lost, drawn to scale, so the gap is visible before it is read.
//  - Elastic period pill (same gesture as the Home filters): you are choosing a slice of time.
//  - Challan rows fold in like paper slips as they scroll in (ScrollTrigger.batch on Lenis).
//  - ITC-04 table rows type in row by row; switching tables cross-fades.
//  - React Bits CountUp for totals, ShinyText on the due-date chip while a filing is close.
import { useGSAP } from "@gsap/react";
import { useQuery } from "@tanstack/react-query";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import CountUp from "../components/bits/CountUp";
import ShinyText from "../components/bits/ShinyText";
import { ChallanRow } from "../components/ChallanRow";
import { GoldReadout } from "../components/GoldReadout";
import { Icon } from "../components/Icon";
import { api, type Challan, type Itc04, type Itc04Period } from "../lib/api";
import { useDesktop } from "../lib/media";
import { useSession } from "../lib/session";
import { VantaBg } from "../motion/VantaFog";

gsap.registerPlugin(ScrollTrigger);

/** Indian financial year of a date, as "26-27" */
export function fyOf(d: Date): string {
  const y = d.getMonth() >= 3 ? d.getFullYear() : d.getFullYear() - 1;
  return `${String(y % 100).padStart(2, "0")}-${String((y + 1) % 100).padStart(2, "0")}`;
}
/** H1 = April to September, H2 = October to March */
export const halfOf = (d: Date): Itc04Period => (d.getMonth() >= 3 && d.getMonth() <= 8 ? "H1" : "H2");

const PERIODS: { code: Itc04Period; label: string; hint: string }[] = [
  { code: "H1", label: "Apr – Sep", hint: "Half-year 1" },
  { code: "H2", label: "Oct – Mar", hint: "Half-year 2" },
  { code: "FY", label: "Full year", hint: "Annual filers" },
];

function dueChip(due: string) {
  const days = Math.ceil((new Date(due).getTime() - Date.now()) / 86_400_000);
  const date = new Date(due).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
  if (days < 0) return { text: `ITC-04 was due ${date}`, tone: "bg-bad text-cream", urgent: true };
  if (days <= 30) return { text: `ITC-04 due in ${days} day${days === 1 ? "" : "s"} · ${date}`, tone: "bg-warn text-cream", urgent: true };
  return { text: `ITC-04 due ${date}`, tone: "bg-white/10 text-cream", urgent: false };
}

export default function Compliance() {
  const session = useSession()!;
  const desktop = useDesktop();
  const today = new Date();
  const thisFy = fyOf(today);
  const lastFy = fyOf(new Date(today.getFullYear() - 1, today.getMonth(), 1));
  const [fy, setFy] = useState(thisFy);
  const [period, setPeriod] = useState<Itc04Period>(halfOf(today));

  const itc = useQuery({ queryKey: ["itc04", session.shopId, fy, period], queryFn: () => api.itc04(session.shopId, fy, period) });
  const range = itc.data?.period;
  const list = useQuery({
    queryKey: ["challans", session.shopId, range?.start, range?.end],
    queryFn: () => api.challans(session.shopId, { start: range!.start, end: range!.end }),
    enabled: !!range,
  });

  return (
    <div className="grid grid-cols-1 gap-6" data-testid="compliance">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <p className="label">GST · job work</p>
          <h1 className="text-4xl lg:text-5xl">Challans &amp; ITC-04</h1>
          <p className="mt-1 max-w-xl text-muted">
            Every time gold leaves for a karigar or comes back, SonaSetu makes the delivery challan that must travel with it.
            At filing time the same entries become your ITC-04 rows.
          </p>
        </div>
        <PeriodPicker fy={fy} fys={[thisFy, lastFy]} setFy={setFy} period={period} setPeriod={setPeriod} />
      </header>

      {itc.isError && <p className="card p-5 text-bad">The ITC-04 summary could not load. Check that the API is running.</p>}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1.25fr_1fr]">
        <PeriodHero data={itc.data} loading={itc.isLoading} />
        <Attention challans={list.data ?? []} still={itc.data?.still_with_job_workers ?? []} loading={list.isLoading} />
      </div>

      <Itc04Preview data={itc.data} shopId={session.shopId} fy={fy} period={period} desktop={desktop} />

      <ChallanList challans={list.data ?? []} loading={list.isLoading || itc.isLoading} label={range ? itc.data!.period.label : ""} />
    </div>
  );
}

function PeriodPicker({ fy, fys, setFy, period, setPeriod }: {
  fy: string; fys: string[]; setFy: (f: string) => void; period: Itc04Period; setPeriod: (p: Itc04Period) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const pill = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    const btn = box.current?.querySelector<HTMLElement>(`[data-p="${period}"]`);
    if (btn && pill.current) gsap.to(pill.current, { x: btn.offsetLeft, width: btn.offsetWidth, autoAlpha: 1, duration: 0.5, ease: "elastic.out(1, 0.8)" });
  }, [period]);

  return (
    <div className="flex flex-wrap items-center gap-2">
      <label className="flex items-center gap-2 rounded-full border border-line bg-white/70 px-3 text-sm">
        <Icon name="calendar" />
        <span className="sr-only">Financial year</span>
        <select value={fy} onChange={(e) => setFy(e.target.value)} className="!min-h-[44px] bg-transparent font-semibold outline-none" data-testid="fy-select">
          {fys.map((f) => <option key={f} value={f}>FY 20{f.replace("-", "–")}</option>)}
        </select>
      </label>
      <div ref={box} role="tablist" aria-label="Filing period" className="relative flex gap-1 rounded-full border border-line bg-white/70 p-1">
        <span ref={pill} aria-hidden className="invisible absolute left-0 top-1 h-[calc(100%-0.5rem)] rounded-full bg-ink" />
        {PERIODS.map((p) => (
          <button key={p.code} data-p={p.code} role="tab" aria-selected={period === p.code} title={p.hint} onClick={() => setPeriod(p.code)}
            className={`relative z-10 !min-h-[40px] whitespace-nowrap rounded-full px-4 text-sm font-semibold transition-colors ${period === p.code ? "text-gold" : "text-muted hover:text-ink"}`}>
            {p.label}
          </button>
        ))}
      </div>
    </div>
  );
}

function PeriodHero({ data, loading }: { data?: Itc04; loading: boolean }) {
  const bars = useRef<HTMLDivElement>(null);
  const t = data?.totals;
  const max = Math.max(t?.sent_gross_mg ?? 0, 1);

  useGSAP(() => {
    gsap.fromTo(".flow-bar", { scaleX: 0 }, { scaleX: 1, transformOrigin: "0% 50%", duration: 1.1, stagger: 0.18, ease: "expo.out" });
  }, { scope: bars, dependencies: [t?.sent_gross_mg, t?.back_gross_mg, t?.losses_gross_mg] });

  const due = data ? dueChip(data.period.due) : null;
  return (
    <VantaBg kind="waves" className="rounded-[1.75rem] text-cream shadow-[0_30px_60px_-30px_rgba(28,24,18,0.8)]">
      <div className="flex h-full flex-col gap-5 p-6 lg:p-8" data-testid="period-hero">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <p className="label !text-gold-soft/80">Gold sent to karigars</p>
            <p className="text-sm text-cream/60">{data ? `${data.period.label} · ${fmt(data.period.start)} to ${fmt(data.period.end)}` : "Loading period…"}</p>
          </div>
          {due && (
            <span className={`chip ${due.tone}`} data-testid="due-chip">
              {due.urgent ? <ShinyText text={due.text} color="#faf6ee" shineColor="#f1d9a6" speed={2.4} /> : due.text}
            </span>
          )}
        </div>

        <div className="text-gold">
          {loading || !t ? <span className="font-display text-5xl text-cream/30">— g</span> : <GoldReadout mg={t.sent_gross_mg} size={56} />}
          <p className="text-sm text-cream/60">gross weight on outward challans</p>
        </div>

        {t && (
          <div ref={bars} className="grid gap-3">
            <FlowBar label="Sent out" mg={t.sent_gross_mg} max={max} tone="bg-gold" />
            <FlowBar label="Came back" mg={t.back_gross_mg} max={max} tone="bg-gold-soft" />
            <FlowBar label="Lost in work (Table 5A)" mg={t.losses_gross_mg} max={max} tone="bg-bad" min />
          </div>
        )}

        {t && (
          <div className="mt-auto grid grid-cols-2 gap-3 text-center">
            <div className="rounded-2xl bg-white/5 p-3">
              <p className="num font-display text-3xl"><CountUp to={t.challans_out} duration={1} /></p>
              <p className="text-xs text-cream/60">outward challans</p>
            </div>
            <div className="rounded-2xl bg-white/5 p-3">
              <p className="num font-display text-3xl"><CountUp to={t.challans_back} duration={1} /></p>
              <p className="text-xs text-cream/60">return challans</p>
            </div>
          </div>
        )}
      </div>
    </VantaBg>
  );
}

function FlowBar({ label, mg, max, tone, min = false }: { label: string; mg: number; max: number; tone: string; min?: boolean }) {
  // Losses are small next to what was sent; give them a visible sliver so a non-zero loss never disappears.
  const pct = Math.max((mg / max) * 100, min && mg > 0 ? 3 : 0);
  return (
    <div>
      <div className="flex items-baseline justify-between text-sm">
        <span className="text-cream/75">{label}</span>
        <span className="num text-cream">{(mg / 1000).toFixed(3)} g</span>
      </div>
      <div className="mt-1 h-2.5 overflow-hidden rounded-full bg-white/10">
        <div className={`flow-bar h-full rounded-full ${tone}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

function Attention({ challans, still, loading }: { challans: Challan[]; still: string[]; loading: boolean }) {
  const missing = challans.filter((c) => c.missing.length > 0);
  const ref = useRef<HTMLDivElement>(null);
  useGSAP(() => {
    gsap.fromTo(".att-item", { y: 16, autoAlpha: 0 }, { y: 0, autoAlpha: 1, stagger: 0.08, duration: 0.5, ease: "power3.out" });
  }, { scope: ref, dependencies: [missing.length, still.length, loading] });

  return (
    <section ref={ref} className="card grid content-start gap-4 p-5 lg:p-6" data-testid="attention">
      <div className="flex items-center gap-3">
        <span className={`grid size-11 place-items-center rounded-2xl ${missing.length ? "bg-warn/15 text-warn" : "bg-ok/15 text-ok"}`}>
          <Icon name={missing.length ? "alert" : "shield"} />
        </span>
        <div>
          <h2 className="text-2xl">{loading ? "Checking challans…" : missing.length ? `${missing.length} challan${missing.length > 1 ? "s" : ""} need details` : "All challans complete"}</h2>
          <p className="text-sm text-muted">Rule 55 fields: names, addresses, GSTIN, HSN, quantity, value.</p>
        </div>
      </div>

      {missing.map((c) => (
        <Link key={c.id} to={`/j/orders/${c.order_code}`} className="att-item flex items-start gap-3 rounded-2xl border border-warn/30 bg-warn/5 p-3 hover:bg-warn/10">
          <span className="num font-semibold">{c.number}</span>
          <span className="text-sm text-muted">{c.order_code} · needs {c.missing.join(", ")}</span>
        </Link>
      ))}

      {still.length > 0 && (
        <div className="att-item rounded-2xl bg-paper p-4">
          <p className="font-semibold">Still with karigars at period end</p>
          <p className="text-sm text-muted">These orders went out but have not come back. They stay open in ITC-04 until they do.</p>
          <div className="mt-2 flex flex-wrap gap-2">
            {still.map((code) => <Link key={code} to={`/j/orders/${code}`} className="chip bg-ink text-gold hover:bg-ink-soft">{code}</Link>)}
          </div>
        </div>
      )}

      <p className="att-item mt-auto text-xs text-muted">
        Gold sent for job work is not a supply, so no GST is charged on these challans. The HSN codes and rates here should be confirmed by your CA before filing.
      </p>
    </section>
  );
}

function Itc04Preview({ data, shopId, fy, period, desktop }: { data?: Itc04; shopId: string; fy: string; period: Itc04Period; desktop: boolean }) {
  const [tab, setTab] = useState<"4" | "5a">("4");
  const box = useRef<HTMLDivElement>(null);
  const table = tab === "4" ? data?.table4 : data?.table5a;
  const unverified = useMemo(() => new Set(data?.table4.unverified_headers ?? []), [data]);

  useGSAP(() => {
    gsap.fromTo(".itc-row", { autoAlpha: 0, x: -12 }, { autoAlpha: 1, x: 0, stagger: 0.05, duration: 0.4, ease: "power2.out" });
  }, { scope: box, dependencies: [tab, data?.period.code, data?.period.fy, table?.rows.length] });

  return (
    <section ref={box} className="card grid grid-cols-1 gap-4 p-5 lg:p-6" data-testid="itc04">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <p className="label">GSTN offline tool</p>
          <h2 className="text-3xl">ITC-04 preview</h2>
          <p className="text-sm text-muted">Paste each CSV into the matching sheet of the ITC-04 offline tool, then Validate and Generate JSON.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <a className="btn-gold !min-h-[44px] px-5" href={api.itc04Url(shopId, fy, period, "zip")} data-testid="itc04-zip" download>
            <Icon name="down" /> Download both (.zip)
          </a>
          <a className="btn-ghost !min-h-[44px] px-4 text-sm" href={api.itc04Url(shopId, fy, period, "4")} download>Table 4 CSV</a>
          <a className="btn-ghost !min-h-[44px] px-4 text-sm" href={api.itc04Url(shopId, fy, period, "5a")} download>Table 5A CSV</a>
        </div>
      </div>

      <div role="tablist" className="flex flex-wrap gap-2">
        {([["4", "Table 4 · sent out", data?.table4.rows.length], ["5a", "Table 5A · came back", data?.table5a.rows.length]] as const).map(([k, l, n]) => (
          <button key={k} role="tab" aria-selected={tab === k} onClick={() => setTab(k)}
            className={`chip !min-h-[40px] px-4 text-sm font-semibold transition-colors ${tab === k ? "bg-ink text-gold" : "bg-line text-muted hover:text-ink"}`}>
            {l} <span className="ml-1 opacity-60">{n ?? 0} {n === 1 ? "row" : "rows"}</span>
          </button>
        ))}
      </div>

      {!table ? <p className="text-muted">Loading rows…</p> : table.rows.length === 0 ? (
        <p className="rounded-2xl bg-paper p-5 text-muted">No {tab === "4" ? "outward" : "return"} challans in this period.</p>
      ) : (
        <div className="max-w-full overflow-x-auto rounded-2xl border border-line">
          <table className="w-full min-w-[56rem] text-left text-sm">
            <thead className="bg-paper">
              <tr>
                {table.headers.map((h, i) => (
                  <th key={i} className={`whitespace-nowrap px-3 py-2 font-semibold ${unverified.has(h) && tab === "4" ? "text-warn underline decoration-dashed underline-offset-4" : ""}`}
                    title={unverified.has(h) && tab === "4" ? "Name taken from the GSTN user manual's field list; check it against the offline tool before filing" : undefined}>
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {table.rows.map((r, i) => (
                <tr key={i} className="itc-row border-t border-line">
                  {r.map((v, j) => <td key={j} className="num whitespace-nowrap px-3 py-2">{v || <span className="text-line">—</span>}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {data && (
        <p className="text-xs text-muted">
          {data.note}
          {tab === "4" && unverified.size > 0 && <> Columns underlined in amber ({[...unverified].join(", ")}) come from the GSTN manual's field list; check them against the offline tool you use.</>}
        </p>
      )}
    </section>
  );
}

function ChallanList({ challans, loading, label }: { challans: Challan[]; loading: boolean; label: string }) {
  const [dir, setDir] = useState<"all" | "out" | "back">("all");
  const box = useRef<HTMLDivElement>(null);
  const shown = challans.filter((c) => dir === "all" || c.direction === dir);

  useGSAP(() => {
    const rows = gsap.utils.toArray<HTMLElement>(".challan-row");
    gsap.set(rows, { autoAlpha: 0, rotateX: -55, y: 24, transformPerspective: 800, transformOrigin: "50% 0%" });
    ScrollTrigger.batch(rows, {
      start: "top 92%",
      once: true,
      onEnter: (els) => gsap.to(els, { autoAlpha: 1, rotateX: 0, y: 0, stagger: 0.08, duration: 0.7, ease: "back.out(1.4)" }),
    });
    ScrollTrigger.refresh();
  }, { scope: box, dependencies: [shown.length, dir] });

  return (
    <section ref={box} className="grid grid-cols-1 gap-4" data-testid="challan-list">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-3xl">Delivery challans</h2>
          <p className="text-sm text-muted">{label ? `${label} · ` : ""}three copies each: consignee, transporter, consigner</p>
        </div>
        <div className="flex gap-1 rounded-full border border-line bg-white/70 p-1">
          {([["all", "All"], ["out", "Sent"], ["back", "Returned"]] as const).map(([k, l]) => (
            <button key={k} onClick={() => setDir(k)} aria-pressed={dir === k}
              className={`!min-h-[40px] rounded-full px-4 text-sm font-semibold transition-colors ${dir === k ? "bg-ink text-gold" : "text-muted hover:text-ink"}`}>
              {l} <span className="ml-1 opacity-60">{challans.filter((c) => k === "all" || c.direction === k).length}</span>
            </button>
          ))}
        </div>
      </div>
      {loading ? <p className="text-muted">Loading challans…</p> : shown.length === 0 ? (
        <p className="card p-5 text-muted">No challans in this period yet. Issuing gold makes one automatically.</p>
      ) : (
        <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
          {shown.map((c) => <ChallanRow key={c.id} c={c} />)}
        </div>
      )}
    </section>
  );
}

const fmt = (d: string) => new Date(d).toLocaleDateString("en-IN", { day: "numeric", month: "short" });
