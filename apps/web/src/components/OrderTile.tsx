import { useTranslation } from "react-i18next";
import { Link } from "react-router-dom";
import type { Karigar, Order } from "../lib/api";
import type { OutboxItem } from "../lib/db";
import { cleanName } from "../lib/hooks";
import SpotlightCard from "./bits/SpotlightCard";
import { Icon } from "./Icon";

const TONE: Record<string, string> = {
  draft: "bg-gold-soft text-ink", issued: "bg-ink text-gold", in_progress: "bg-ink text-gold",
  returned: "bg-ok/10 text-ok", reconciled: "bg-ok/10 text-ok", settled: "bg-ok/15 text-ok",
  disputed: "bg-bad/10 text-bad", cancelled: "bg-line text-muted",
  pending: "bg-gold-soft text-ink", syncing: "bg-gold-soft text-ink", synced: "bg-ink text-gold",
  failed: "bg-bad/10 text-bad",
};

export function StatusChip({ status }: { status: string }) {
  const { t } = useTranslation();
  return <span className={`chip ${TONE[status] ?? "bg-line text-muted"}`}>{t(`status.${status}`, status)}</span>;
}

export function daysLeft(due: string | null): { label: string; urgent: boolean } | null {
  if (!due) return null;
  const d = Math.round((new Date(due + "T00:00:00").getTime() - new Date(new Date().toDateString()).getTime()) / 86400000);
  if (d < 0) return { label: `${-d} day${d === -1 ? "" : "s"} late`, urgent: true };
  if (d === 0) return { label: "due today", urgent: true };
  return { label: `due in ${d} day${d === 1 ? "" : "s"}`, urgent: d <= 2 };
}

/** One order as a card; the gold spotlight follows the finger or pointer. */
export function OrderTile({ order, karigar, local }: { order: Order; karigar?: Karigar; local?: OutboxItem }) {
  const due = daysLeft(order.due_date);
  const status = local && local.status !== "synced" && order.status === "draft" ? local.status : order.status;
  return (
    <SpotlightCard theme="light" spotlightColor="rgba(217, 164, 65, 0.35)" intensity={0.3} spotlightSize={260}
      borderGlow={0.8} className="!rounded-[1.25rem] !border-line !bg-white/80">
      <Link to={order.status === "draft" && !local ? `/j/issue?order=${order.code}` : `/j/orders/${order.code}`}
        className="flex items-start gap-3 p-4" data-testid={`order-${order.code}`}>
        <div className="grid size-12 shrink-0 place-items-center rounded-2xl bg-ink font-display text-sm font-semibold text-gold">
          {order.code.split("-")[1]}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-semibold">{order.code}</span>
            <StatusChip status={status} />
          </div>
          <p className="truncate text-base">{order.design ?? order.process}</p>
          <p className="truncate text-sm text-muted">
            {cleanName(karigar?.name)} · {order.process.replace("_", " ")}
            {order.pieces && order.pieces > 1 ? ` · ${order.pieces} pcs` : ""}
          </p>
          {due && order.status !== "settled" && order.status !== "returned" && (
            <p className={`mt-1 text-sm font-medium ${due.urgent ? "text-bad" : "text-muted"}`}>{due.label}</p>
          )}
        </div>
        <Icon name="arrow" className="mt-3 size-5 shrink-0 text-muted" />
      </Link>
    </SpotlightCard>
  );
}
