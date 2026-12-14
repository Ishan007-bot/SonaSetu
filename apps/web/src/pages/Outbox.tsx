// The phone's outbox: every entry made here, waiting or sealed (build.md section 8, "Offline").
import { useState } from "react";
import AnimatedList from "../components/bits/AnimatedList";
import DecryptedText from "../components/bits/DecryptedText";
import ShinyText from "../components/bits/ShinyText";
import { Icon } from "../components/Icon";
import { StatusChip } from "../components/OrderTile";
import type { OutboxItem } from "../lib/db";
import { mgToGrams } from "../lib/gold";
import { useOnline, useOutbox } from "../lib/hooks";
import { discard, processOutbox, retryFailed } from "../lib/outbox";
import { useSession } from "../lib/session";

function when(iso: string) {
  return new Date(iso).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

function Row({ item }: { item: OutboxItem }) {
  return (
    <div className="grid gap-1.5 py-1" data-testid={`outbox-${item.order_code}`} data-status={item.status}>
      <div className="flex items-center justify-between gap-2">
        <span className="truncate font-semibold">{item.label}</span>
        <StatusChip status={item.status} />
      </div>
      <p className="num text-sm text-muted">
        <span className="mr-1.5 rounded-full bg-line px-2 py-0.5 text-xs font-semibold text-ink">{item.kind === "return" ? "Return" : "Issue"}</span>
        {item.reading} g at {item.purity_ppt} → {mgToGrams(item.fine_mg)} g fine{item.scrap ? ` · scrap ${item.scrap.reading} g` : ""} · {when(item.client_created_at)}
      </p>
      {item.status === "synced" && item.result ? (
        <p className="font-mono text-xs text-gold-deep">
          #{item.result.seq} <DecryptedText text={item.result.hash.slice(0, 32) + "…"} animateOn="view" sequential speed={20} characters="0123456789abcdef" />
        </p>
      ) : item.status === "failed" ? (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-bad">{item.last_error}</span>
          <button className="chip bg-ink text-cream" onClick={() => void retryFailed(item.id)}>Retry</button>
          <button className="chip bg-line" onClick={() => void discard(item.id)}><Icon name="trash" className="size-4" /> Discard</button>
        </div>
      ) : (
        <p className="text-sm"><ShinyText text={item.photo ? "Photo and entry waiting for the network" : "Entry waiting for the network"} color="#9a5b00" shineColor="#d9a441" speed={2.4} /></p>
      )}
    </div>
  );
}

export default function Outbox() {
  const session = useSession()!;
  const online = useOnline();
  const items = useOutbox(session.shopId);
  const [busy, setBusy] = useState(false);
  const waiting = items.filter((i) => i.status === "pending" || i.status === "syncing").length;

  return (
    <div className="grid gap-5">
      <div>
        <h1 className="text-3xl">Sync</h1>
        <p className="text-muted">Everything entered on this phone. Entries are sealed into the shop ledger when the phone is online.</p>
      </div>
      <div className="card flex items-center justify-between gap-3 p-4">
        <div>
          <p className="font-semibold">{online ? "Online" : "Offline"}</p>
          <p className="text-sm text-muted">{waiting ? `${waiting} waiting to seal` : "Nothing waiting"}</p>
        </div>
        <button className="btn-ink h-12" disabled={!online || busy || !waiting}
          onClick={async () => { setBusy(true); await processOutbox(); setBusy(false); }}>
          <Icon name="sync" /> Sync now
        </button>
      </div>
      {items.length === 0 ? (
        <p className="card p-6 text-center text-muted">Nothing entered on this phone yet.</p>
      ) : (
        <AnimatedList key={items.map((i) => i.id + i.status).join()} items={items.map((i) => ({ id: i.id, title: i.label }))}
          renderItem={(_, index) => <Row item={items[index]} />}
          theme="light" accentColor="#D9A441" animation="slide" stagger={0.05} showGradients={false}
          frame={false} width="100%" maxHeight="none" gap={10} enableArrowNavigation={false}
          itemClassName="!rounded-[1.1rem] !border !border-line !bg-white/80 !px-4 !py-3" />
      )}
    </div>
  );
}
