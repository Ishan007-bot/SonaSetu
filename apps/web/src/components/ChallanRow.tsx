// One GST delivery challan (Rule 55) as a row: number, direction, weight, value, and the PDF.
// Opening the PDF draws a GSAP progress line along the bottom of the row while WeasyPrint renders
// it (first render takes a second; later ones come from the server cache).
import gsap from "gsap";
import { useRef, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { api, type Challan } from "../lib/api";
import { Icon } from "./Icon";

export const rupees = (paise: number) =>
  "₹" + (paise / 100).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

export function DirectionChip({ direction }: { direction: string }) {
  return direction === "out"
    ? <span className="chip bg-ink text-gold">Sent to karigar</span>
    : <span className="chip bg-ok/15 text-ok">Returned</span>;
}

export function ChallanRow({ c, showOrder = true }: { c: Challan; showOrder?: boolean }) {
  const line = useRef<HTMLSpanElement>(null);
  const [busy, setBusy] = useState(false);
  const [checkError, setCheckError] = useState<string | null>(null);
  const queryClient = useQueryClient();

  async function check() {
    if (busy) return;
    setBusy(true);
    setCheckError(null);
    try {
      await api.checkChallan(c.id);
      await queryClient.invalidateQueries({ queryKey: ["challans"] });
    } catch (error) {
      setCheckError(error instanceof Error ? error.message : String(error));
    } finally {
      setBusy(false);
    }
  }

  /** Fetch the PDF ourselves so the line tracks the real request, then open it */
  async function open(download: boolean) {
    if (busy) return;
    setBusy(true);
    const tab = download ? null : window.open("", "_blank");
    const tw = gsap.fromTo(line.current, { scaleX: 0, autoAlpha: 1 }, { scaleX: 0.85, duration: 2.4, ease: "power2.out" });
    try {
      const res = await fetch(api.pdfUrl(c.id));
      if (!res.ok) throw new Error(String(res.status));
      const url = URL.createObjectURL(await res.blob());
      if (download) {
        const a = Object.assign(document.createElement("a"), { href: url, download: `${c.number.replace(/\//g, "-")}.pdf` });
        a.click();
      } else if (tab) tab.location.href = url;
      else window.location.href = url;
      setTimeout(() => URL.revokeObjectURL(url), 60_000);
      tw.kill();
      gsap.to(line.current, { scaleX: 1, duration: 0.25, onComplete: () => { gsap.to(line.current, { autoAlpha: 0, delay: 0.3 }); } });
    } catch {
      tab?.close();
      tw.kill();
      gsap.set(line.current, { autoAlpha: 0 });
      alert(`The PDF for ${c.number} could not load. Try again.`);
    } finally {
      setBusy(false);
    }
  }

  return (
    <article className="challan-row relative overflow-hidden rounded-2xl border border-line bg-white/80 p-4" data-testid="challan-row" data-number={c.number}>
      <div className="flex flex-wrap items-start gap-x-4 gap-y-2">
        <span className={`grid size-11 shrink-0 place-items-center rounded-xl ${c.direction === "out" ? "bg-ink text-gold" : "bg-ok/15 text-ok"}`}>
          <Icon name="doc" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="num whitespace-nowrap font-semibold">{c.number}</p>
          <p className="text-sm text-muted">
            {new Date(c.date).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}
            {showOrder && <> · <Link className="whitespace-nowrap underline decoration-line underline-offset-4 hover:text-ink" to={`/j/orders/${c.order_code}`}>{c.order_code}</Link></>}
            {c.job_worker && <> · <span className="whitespace-nowrap">{c.job_worker}</span></>}
          </p>
        </div>
        <div className="text-right">
          <p className="num font-display text-xl">{c.qty_g.toFixed(3)} g</p>
          <p className="num text-sm text-muted">{rupees(c.value_paise)}</p>
        </div>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <DirectionChip direction={c.direction} />
        {c.hsn && <span className="chip bg-line">HSN {c.hsn}</span>}
        <span className="chip bg-line">Entry #{c.ledger_seq}</span>
        {c.missing.length > 0 && (
          <span className="chip bg-warn/20 text-ink" title={c.missing.join(", ")}>Needs: {c.missing.join(", ")}</span>
        )}
        {c.compliance && (
          <span className={`chip ${c.compliance.ok ? "bg-ok/15 text-ok" : "bg-warn/20 text-ink"}`}
            title={c.compliance.issues.map((i) => `${i.field}: ${i.problem}`).join("\n")}>
            {c.compliance.ok ? "Compliance passed" : `${c.compliance.issues.length} compliance issue${c.compliance.issues.length === 1 ? "" : "s"}`}
          </span>
        )}
        <span className="ml-auto flex gap-2">
          <button className="btn-ghost !min-h-[40px] px-4 text-sm" onClick={check} disabled={busy}>
            {busy ? "Checking…" : "Check"}
          </button>
          <button className="btn-ghost !min-h-[40px] px-4 text-sm" onClick={() => open(false)} disabled={busy} aria-label={`View ${c.number}`}>View</button>
          <button className="btn-ink !min-h-[40px] px-4 text-sm" onClick={() => open(true)} disabled={busy} aria-label={`Download ${c.number}`}>
            <Icon name="down" /> PDF
          </button>
        </span>
      </div>
      {checkError && <p role="alert" className="mt-2 text-sm text-bad">{checkError}</p>}
      {c.compliance && (c.compliance.issues.length > 0 || c.compliance.reminders.length > 0) && (
        <div className="mt-3 rounded-xl bg-line/40 p-3 text-sm" data-testid="compliance-check" data-ok={String(c.compliance.ok)}>
          <p className="mb-1 flex items-center gap-2 text-xs text-muted">
            Compliance Agent · <span data-testid="compliance-mode">{c.compliance.mode === "live" ? "Lyzr live" : c.compliance.mode}</span>
          </p>
          {c.compliance.issues.length > 0 && (
            <ul className="mb-2 grid gap-1" data-testid="compliance-issues">
              {c.compliance.issues.map((i) => (
                <li key={i.field}><span className="font-semibold">{i.field}:</span> {i.problem} <span className="text-muted">({i.rule})</span></li>
              ))}
            </ul>
          )}
          <ul className="grid gap-1 text-muted" data-testid="compliance-reminders">
            {c.compliance.reminders.map((r) => <li key={r}>{r}</li>)}
          </ul>
        </div>
      )}
      <span ref={line} aria-hidden className="invisible absolute inset-x-0 bottom-0 h-1 origin-left bg-gradient-to-r from-gold-deep via-gold to-gold-soft" />
    </article>
  );
}
