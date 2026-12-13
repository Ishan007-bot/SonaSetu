// Ledger chain (build.md 8: "blocks with short hashes, the tamper button, verify result"; 8.1: ledger blocks
// enter with GSAP, tamper -> GSAP shake and a red break line, DecryptedText for hashes).
// The tamper demo quietly changes a sealed weight in the database; verify then names the exact entry where the
// chain breaks. Restore puts the original back (worked out from the stored hash).
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useRef, useState } from "react";
import DecryptedText from "../../components/bits/DecryptedText";
import { Icon } from "../../components/Icon";
import { control, type ChainBlock, type ControlSnapshot } from "../../lib/api";

const KIND: Record<string, string> = {
  ISSUE: "Issued", RETURN_PIECE: "Piece back", RETURN_SCRAP: "Scrap back", RECOVERY_ALLOC: "Recovered", ADJUSTMENT: "Adjusted",
};

export function Chain({ shopId, chain, verify, adminKey }:
  { shopId: string; chain: ChainBlock[]; verify: ControlSnapshot["verify"]; adminKey: string | null }) {
  const ref = useRef<HTMLDivElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tampered, setTampered] = useState<number | null>(null);
  const head = chain.at(-1)?.seq ?? 0;
  const broken = verify.ok === false ? verify.broken_at_seq ?? null : null;
  const seen = useRef<number>(0);

  // a new block drops in on top of the chain and its link draws
  useGSAP(() => {
    const fresh = gsap.utils.toArray<HTMLElement>(".cblk", ref.current).filter((el) => Number(el.dataset.seq) > seen.current);
    if (fresh.length) {
      gsap.fromTo(fresh, { y: -26, autoAlpha: 0, rotateX: 40 }, { y: 0, autoAlpha: 1, rotateX: 0, duration: 0.7, stagger: 0.1, ease: "back.out(1.6)" });
      gsap.fromTo(fresh.map((el) => el.querySelector(".clink")).filter(Boolean), { scaleY: 0 }, { scaleY: 1, duration: 0.5, delay: 0.3, transformOrigin: "50% 0%" });
    }
    seen.current = head;
  }, { scope: ref, dependencies: [head] });

  // tamper: the broken block shakes and a red line runs down every block after it
  useGSAP(() => {
    if (broken == null) return;
    gsap.fromTo(`.cblk[data-seq="${broken}"]`, { x: -10 }, { x: 0, duration: 0.6, ease: "elastic.out(1.2, 0.25)" });
    gsap.fromTo(".break-line", { scaleY: 0 }, { scaleY: 1, duration: 0.9, ease: "power2.inOut", transformOrigin: "50% 0%" });
  }, { scope: ref, dependencies: [broken] });

  async function act(kind: "tamper" | "restore", seq: number) {
    if (!adminKey) return;
    setBusy(true);
    setError(null);
    try {
      if (kind === "tamper") { await control.tamper(adminKey, shopId, seq); setTampered(seq); }
      else { await control.restore(adminKey, shopId, seq); setTampered(null); }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  const target = tampered ?? broken ?? chain.at(-2)?.seq ?? chain.at(-1)?.seq ?? null;
  return (
    <section ref={ref} className="grid min-w-0 content-start gap-3 rounded-3xl bg-ink/85 p-4 text-cream ring-1 ring-white/10 backdrop-blur lg:p-5" data-testid="chain">
      <header className="flex flex-wrap items-center gap-2">
        <h2 className="text-xl text-cream">Ledger chain</h2>
        <span className={`chip ml-auto ${verify.ok === false ? "bg-bad/30 text-[#ffb3aa] ring-1 ring-bad" : "bg-ok/25 text-[#9be3b6] ring-1 ring-ok/50"}`} data-testid="verify-chip">
          <Icon name="shield" className="size-4" />
          {verify.ok === false ? `Broken at #${broken}` : `Verified · ${verify.count ?? chain.length} entries`}
        </span>
      </header>
      <ol className="relative grid gap-0 [perspective:900px]">
        {chain.length === 0 && <li className="text-cream/60">No entries yet.</li>}
        {[...chain].reverse().map((b, i, arr) => {
          const bad = broken != null && b.seq >= broken;
          return (
            <li key={b.seq} className="cblk relative" data-seq={b.seq}>
              <div className={`grid gap-1 rounded-2xl px-3 py-2.5 ring-1 ${bad ? "bg-bad/15 ring-bad/70" : b.seq === head ? "bg-gold/10 ring-gold/70" : "bg-white/[0.04] ring-white/10"}`}>
                <div className="flex items-center gap-2 text-sm">
                  <span className="num font-semibold">#{b.seq}</span>
                  <span className="text-cream/65">{KIND[b.kind] ?? b.kind}</span>
                  <span className="num ml-auto font-display text-lg">{b.gross_g.toFixed(3)} g</span>
                </div>
                <div className="flex items-center gap-2 text-xs text-cream/55">
                  <span className="num">{b.order_code ?? "—"}</span>
                  <span className="ml-auto font-mono" title={b.hash}>
                    {b.seq === head
                      ? <DecryptedText text={b.hash.slice(0, 16)} animateOn="view" sequential speed={40} className="text-gold-soft" encryptedClassName="text-cream/35" />
                      : <span>{b.hash.slice(0, 16)}</span>}
                  </span>
                </div>
              </div>
              {i < arr.length - 1 && (
                <span className={`clink mx-auto block h-3 w-0.5 ${bad && arr[i + 1].seq >= (broken ?? 0) ? "bg-bad" : "bg-gold/60"}`} aria-hidden />
              )}
            </li>
          );
        })}
        {broken != null && <span className="break-line pointer-events-none absolute top-0 bottom-0 -left-2 w-1 rounded bg-bad" aria-hidden />}
      </ol>
      {adminKey ? (
        <div className="flex flex-wrap items-center gap-2 border-t border-white/10 pt-3">
          <button className="btn h-11 bg-bad/80 px-4 text-cream hover:bg-bad disabled:opacity-50" disabled={busy || target == null || broken != null}
            onClick={() => target != null && act("tamper", target)} data-testid="tamper">
            <Icon name="alert" className="size-4" /> Tamper #{target}
          </button>
          <button className="btn h-11 border border-white/20 px-4 text-cream disabled:opacity-40" disabled={busy || broken == null}
            onClick={() => broken != null && act("restore", tampered ?? broken)} data-testid="restore">
            Restore
          </button>
          <span className="text-xs text-cream/50">Adds 0.500 g to a sealed entry straight in the database.</span>
          {error && <p className="w-full text-sm text-[#ff9b8f]">{error}</p>}
        </div>
      ) : (
        <p className="border-t border-white/10 pt-3 text-xs text-cream/50">Unlock admin to run the tamper demo.</p>
      )}
    </section>
  );
}
