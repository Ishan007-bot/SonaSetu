// Seal into the ledger. The entry goes to the outbox first (it works offline); the server
// hash-chains it on arrival and the hash decrypts into place when it comes back.
import { useLiveQuery } from "dexie-react-hooks";
import { Link } from "react-router-dom";
import ClickSpark from "../../components/bits/ClickSpark";
import CountUp from "../../components/bits/CountUp";
import DecryptedText from "../../components/bits/DecryptedText";
import ShinyText from "../../components/bits/ShinyText";
import { Icon } from "../../components/Icon";
import { api } from "../../lib/api";
import { db } from "../../lib/db";
import { mgToGrams } from "../../lib/gold";

/** 64 hex characters in four groups of 16, so the hash wraps cleanly and reads like a ledger stamp */
export const groupHash = (h: string) => (h.match(/.{1,16}/g) ?? [h]).join(" ");

export function SealSummary({ rows }: { rows: [string, string][] }) {
  return (
    <dl className="card divide-y divide-line">
      {rows.map(([k, v]) => (
        <div key={k} className="flex items-baseline justify-between gap-4 px-5 py-3">
          <dt className="text-muted">{k}</dt>
          <dd className="num text-right font-semibold">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

export function SealButton({ onSeal, disabled }: { onSeal: () => void; disabled?: boolean }) {
  return (
    <ClickSpark sparkColor={["#d9a441", "#f1d9a6", "#a8761f"]} sparkCount={14} sparkRadius={46} sparkSize={12}
      duration={650} shape="star" glow={0.6}>
      <button className="btn-gold h-16 w-full text-xl" onClick={onSeal} disabled={disabled} data-testid="seal">
        <Icon name="lock" className="size-6" /> Seal into ledger
      </button>
    </ClickSpark>
  );
}

/** The receipt after sealing: follows the outbox item live. */
export function SealReceipt({ id, onAnother }: { id: string; onAnother: () => void }) {
  const item = useLiveQuery(() => db.outbox.get(id), [id]);
  if (!item) return null;
  const synced = item.status === "synced" && item.result;

  return (
    <div className="grid gap-5" data-testid="receipt" data-status={item.status}>
      <div className="relative overflow-hidden rounded-[1.6rem] bg-ink p-6 text-cream">
        <div aria-hidden className="absolute -right-16 -top-16 size-56 rounded-full bg-gold/20 blur-3xl" />
        <p className="label !text-gold-soft/70">{synced ? `Sealed · entry #${item.result!.seq}` : "Saved on this phone"}</p>
        <p className="mt-2 font-display text-5xl font-semibold">
          <CountUp to={item.fine_mg / 1000} decimals={3} duration={1.4} trigger="load" className="num" />
          <span className="ml-2 text-xl text-gold-soft">g fine</span>
        </p>
        <p className="text-cream/70">{item.reading} g gross at {item.purity_ppt} · {item.order_code}</p>

        <div className="mt-5 rounded-2xl bg-white/5 p-4">
          <p className="label !text-cream/50">Ledger hash</p>
          {synced ? (
            <p className="mt-1 break-all font-mono text-sm text-gold" data-testid="entry-hash">
              <DecryptedText key={item.result!.hash} text={groupHash(item.result!.hash)} animateOn="view" sequential
                speed={18} characters="0123456789abcdef" revealDirection="start" />
            </p>
          ) : (
            <p className="mt-1 break-all font-mono text-sm text-cream/40" aria-label="Waiting for the server">
              <DecryptedText text={groupHash("0".repeat(64))} animateOn="view" loop loopDelay={300} speed={40}
                characters="0123456789abcdef" />
            </p>
          )}
          {synced && (
            <p className="mt-2 text-xs text-cream/50">Links to #{item.result!.seq - 1}: {item.result!.prev_hash.slice(0, 16)}…</p>
          )}
        </div>

        {!synced && item.status !== "failed" && (
          <p className="mt-4 text-cream/80" data-testid="pending-note">
            <ShinyText text={navigator.onLine ? "Sealing into the shop ledger…" : "Offline. It will be sealed automatically when you are back online."}
              color="#f1d9a6" shineColor="#ffffff" speed={2.2} />
          </p>
        )}
        {item.status === "failed" && <p className="mt-4 text-bad">The server refused this entry: {item.last_error}</p>}
        {synced && item.result!.flags.length > 0 && (
          <div className="mt-4 flex flex-wrap gap-2">
            {item.result!.flags.map((f) => <span key={f} className="chip bg-warn/20 text-gold-soft">{f.replace(/_/g, " ")}</span>)}
          </div>
        )}
        {synced && item.result!.challan && (
          <a href={api.pdfUrl(item.result!.challan.id)} target="_blank" rel="noreferrer" data-testid="receipt-challan"
            className="mt-4 flex items-center gap-3 rounded-2xl border border-gold/30 bg-gold/10 p-3 transition-colors hover:bg-gold/20">
            <span className="grid size-10 shrink-0 place-items-center rounded-xl bg-gold text-ink"><Icon name="doc" /></span>
            <span className="min-w-0">
              <span className="block text-xs text-cream/60">GST delivery challan · Rule 55</span>
              <span className="num block font-semibold text-gold">{item.result!.challan.number}</span>
            </span>
            <span className="ml-auto whitespace-nowrap text-sm text-cream/70">Open PDF</span>
          </a>
        )}
        {!synced && <p className="mt-4 text-xs text-cream/50">The delivery challan is made when this entry is sealed.</p>}
      </div>

      <div className="grid grid-cols-2 gap-3">
        <button className="btn-ghost h-14" onClick={onAnother}>Issue another</button>
        <Link className="btn-ink h-14" to={`/j/orders/${item.order_code}`}>Order card</Link>
      </div>
      <p className="text-center text-sm text-muted">{mgToGrams(item.gross_mg)} g gross · declared purity · the karigar confirms by voice (M8)</p>
    </div>
  );
}
