// The shop's ledger chain as linked blocks: each block carries the hash of the one before it.
// New blocks slide in and the link draws between them (build.md 8.1, home tile).
import { useGSAP } from "@gsap/react";
import { useQuery } from "@tanstack/react-query";
import gsap from "gsap";
import { useRef } from "react";
import { Link } from "react-router-dom";
import { api, type Order } from "../lib/api";
import { mgToGrams } from "../lib/gold";
import { Icon } from "./Icon";

const KIND: Record<string, string> = {
  ISSUE: "Issued", RETURN_PIECE: "Piece back", RETURN_SCRAP: "Scrap back", RECOVERY_ALLOC: "Recovered",
  ADJUSTMENT: "Adjusted",
};

export function ChainTile({ shopId, orders }: { shopId: string; orders: Order[] }) {
  const entries = useQuery({ queryKey: ["entries", shopId], queryFn: () => api.entries(shopId) });
  const verify = useQuery({ queryKey: ["verify", shopId], queryFn: () => api.verify(shopId), refetchInterval: 30_000 });
  const ref = useRef<HTMLDivElement>(null);
  const codeById = new Map(orders.map((o) => [o.id, o.code]));
  const last = (entries.data ?? []).slice(-4);
  const head = last.at(-1)?.seq ?? 0;

  useGSAP(() => {
    if (!last.length) return;
    const tl = gsap.timeline({ scrollTrigger: { trigger: ref.current, start: "top 85%", once: true } });
    tl.from(".blk", { y: 24, autoAlpha: 0, rotateX: -35, transformOrigin: "50% 0%", stagger: 0.14, duration: 0.6 })
      .from(".lnk", { scaleX: 0, transformOrigin: "0% 50%", stagger: 0.14, duration: 0.4, ease: "power2.inOut" }, 0.25)
      .from(".blk-head", { boxShadow: "0 0 0 0 rgba(217,164,65,0)", duration: 0.01 })
      .to(".blk-head", { boxShadow: "0 0 0 6px rgba(217,164,65,0.18)", repeat: -1, yoyo: true, duration: 1.2, ease: "sine.inOut" });
  }, { scope: ref, dependencies: [head] });

  const ok = verify.data?.ok;
  return (
    <div ref={ref} className="card flex h-full min-w-0 flex-col gap-4 p-5" data-testid="chain-tile">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="label">Ledger chain</p>
          <h2 className="mt-1 text-2xl">Every entry sealed to the last</h2>
        </div>
        <span className={`chip ${ok === false ? "bg-bad/10 text-bad" : "bg-ok/10 text-ok"}`}>
          <Icon name="shield" className="size-4" />
          {verify.isLoading ? "Checking" : ok === false ? `Broken at #${verify.data?.broken_at_seq}` : ok ? "Verified" : "Offline"}
        </span>
      </div>

      {entries.isLoading && <p className="text-muted">Loading entries…</p>}
      {!entries.isLoading && last.length === 0 && <p className="text-muted">No entries yet. Issue gold to seal the first one.</p>}

      <div className="flex items-stretch gap-0 overflow-x-auto pb-1 [perspective:800px]">
        {last.map((e, i) => (
          <div key={e.id} className="flex items-center">
            <div className={`blk ${e.seq === head ? "blk-head border-gold" : "border-line"} grid w-36 shrink-0 gap-1 rounded-2xl border bg-white p-3`}>
              <div className="flex items-center justify-between text-xs text-muted">
                <span className="font-semibold text-ink">#{e.seq}</span>
                <span>{KIND[e.kind] ?? e.kind}</span>
              </div>
              <p className="num font-display text-lg">{mgToGrams(e.fine_mg)} g</p>
              <p className="truncate text-xs text-muted">{codeById.get(e.order_id ?? "") ?? "—"}</p>
              <p className="truncate font-mono text-[11px] text-gold-deep" title={e.hash}>{e.hash.slice(0, 10)}…</p>
            </div>
            {i < last.length - 1 && (
              <span className="lnk relative mx-1 block h-0.5 w-6 shrink-0 bg-gold" aria-hidden>
                <span className="absolute -right-0.5 -top-[3px] block size-2 rounded-full bg-gold" />
              </span>
            )}
          </div>
        ))}
      </div>
      <p className="mt-auto text-sm text-muted">
        Each block stores the fingerprint of the block before it. Change one milligram anywhere and every later seal stops matching.
      </p>
      <Link to="/" className="text-sm font-semibold text-gold-deep hover:underline">See the tamper demo on the story page →</Link>
    </div>
  );
}
