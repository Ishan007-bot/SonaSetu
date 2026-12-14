// Order timeline (M9): every event on one order in time order, from the ledger, challans, karigar notes and
// agent runs. A gold rail draws itself down the side as you scroll (GSAP ScrollTrigger scrub, in step with
// Lenis), and each event slides in when it reaches the rail: the order's life read as one chain.
import { useGSAP } from "@gsap/react";
import { useQuery } from "@tanstack/react-query";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useRef } from "react";
import { Icon } from "../../components/Icon";
import { api, type TimelineItem } from "../../lib/api";
import { MODE_CHIP } from "./Wastage";

gsap.registerPlugin(ScrollTrigger);

const LOOK: Record<string, [string, string]> = {
  created: ["doc", "bg-line text-ink"],
  issue: ["scale", "bg-gold text-ink"],
  return_piece: ["scale", "bg-gold text-ink"],
  return_scrap: ["scale", "bg-gold-deep text-cream"],
  challan: ["doc", "bg-ink text-gold"],
  recovery_alloc: ["flame", "bg-gold-soft text-gold-deep"],
  settlement: ["rupee", "bg-ink text-gold"],
  approval_approve: ["check", "bg-ok text-cream"],
  approval_reject: ["alert", "bg-warn text-cream"],
  settlement_paid: ["rupee", "bg-ok text-cream"],
  karigar_confirm: ["shield", "bg-ok text-cream"],
  karigar_dispute: ["alert", "bg-warn text-cream"],
  agent_wastage: ["sparkle", "bg-ink text-gold"],
  agent_order: ["sparkle", "bg-ink text-gold"],
};
const look = (k: string): [string, string] =>
  LOOK[k] ?? (k.startsWith("karigar") ? ["mic", "bg-gold/20 text-gold-deep"] : k.startsWith("message") ? ["phone", "bg-gold/15 text-gold-deep"] : ["link", "bg-line text-ink"]);

function when(at: string) {
  const d = new Date(at);
  return d.toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
}

export function OrderTimeline({ code, version }: { code: string; version?: string | number }) {
  const q = useQuery({ queryKey: ["timeline", code, version], queryFn: () => api.timeline(code) });
  const box = useRef<HTMLElement>(null);
  const items: TimelineItem[] = q.data?.items ?? [];

  useGSAP(() => {
    if (!items.length) return;
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches || document.documentElement.dataset.motion === "low";
    if (reduce) return;
    gsap.fromTo(".tl-rail", { scaleY: 0 }, {
      scaleY: 1, transformOrigin: "50% 0%", ease: "none",
      scrollTrigger: { trigger: ".tl-list", start: "top 75%", end: "bottom 60%", scrub: 0.6 },
    });
    gsap.utils.toArray<HTMLElement>(".tl-item").forEach((el) => {
      gsap.fromTo(el, { autoAlpha: 0, x: -24 }, {
        autoAlpha: 1, x: 0, duration: 0.55, ease: "power3.out",
        scrollTrigger: { trigger: el, start: "top 88%", once: true },
      });
      gsap.fromTo(el.querySelector(".tl-dot"), { scale: 0 }, {
        scale: 1, duration: 0.5, ease: "back.out(2.4)",
        scrollTrigger: { trigger: el, start: "top 88%", once: true },
      });
    });
  }, { scope: box, dependencies: [items.length] });

  if (!q.data) return null;
  return (
    <section ref={box} className="grid gap-3" data-testid="order-timeline">
      <h2 className="text-2xl">Timeline</h2>
      <ol className="tl-list relative grid gap-4 pl-12">
        <span aria-hidden className="absolute bottom-3 left-[1.15rem] top-3 w-0.5 rounded-full bg-line" />
        <span aria-hidden className="tl-rail absolute bottom-3 left-[1.15rem] top-3 w-0.5 rounded-full bg-gradient-to-b from-gold via-gold-deep to-gold" />
        {items.map((it, i) => {
          const [icon, tone] = look(it.kind);
          return (
            <li key={`${it.kind}-${it.at}-${i}`} className="tl-item relative" data-kind={it.kind}>
              <span className={`tl-dot absolute -left-12 top-1 grid size-9 place-items-center rounded-full shadow ring-4 ring-paper ${tone}`}>
                <Icon name={icon} className="size-4" />
              </span>
              <div className="card p-4">
                <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
                  <p className="font-semibold">{it.title}</p>
                  {it.mode && <span className={`chip !py-0.5 text-xs ${MODE_CHIP[it.mode]}`}>{it.mode === "live" ? "Lyzr live" : it.mode}</span>}
                  {it.voice && <span className="chip !py-0.5 bg-gold/15 text-xs text-gold-deep">voice</span>}
                  <span className="ml-auto text-xs text-muted">{when(it.at)}</span>
                </div>
                {it.detail && <p className="mt-1 text-sm text-muted">{it.detail}</p>}
                {(it.seq != null || it.challan_id) && (
                  <p className="mt-2 flex flex-wrap gap-3 font-mono text-xs text-muted">
                    {it.seq != null && <span>entry #{it.seq}{it.hash ? ` · ${it.hash.slice(0, 12)}…` : ""}</span>}
                    {it.challan_id && (
                      <a href={api.pdfUrl(it.challan_id)} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-sans text-ink underline decoration-line underline-offset-4">
                        PDF
                      </a>
                    )}
                  </p>
                )}
              </div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
