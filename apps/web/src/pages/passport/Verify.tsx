// Public verify page for a Work Passport (plan.md screen 8; build.md 5.9, route /verify/:token; M12).
// The browser fetches the exact signed text and the issuer's public key and checks the Ed25519 signature itself
// (lib/passportVerify.ts). What the page shows is parsed from that same text, so it shows only what was signed.
// A seal is stamped on when valid (GSAP); "Change a number" edits the text locally and checks again -> invalid.
import { useGSAP } from "@gsap/react";
import { useQuery } from "@tanstack/react-query";
import gsap from "gsap";
import { useMemo, useRef, useState } from "react";
import { useParams } from "react-router-dom";
import ShinyText from "../../components/bits/ShinyText";
import { Mark, Wordmark } from "../../components/AppShell";
import { Icon } from "../../components/Icon";
import { passport } from "../../lib/api";
import { verifyPassport } from "../../lib/passportVerify";

interface Payload {
  issuer: string; token: string; audience: string; issued_at: string; expires_at: string; consented: string[];
  karigar: { name: string; skills: string[]; synthetic: boolean };
  summary: Record<string, string | number | null>;
}
const LABEL: Record<string, string> = {
  orders_completed: "Orders completed", months_active: "Months active", shops_worked_with: "Jewellers worked with",
  on_time_pct: "Returned on time", orders_with_due_date: "Orders with a due date", process: "Main work",
  median_wastage_pct: "Median gold loss", process_median_wastage_pct: "Usual loss for this work",
};
const fmt = (k: string, v: string | number | null) =>
  v === null ? "–" : k.endsWith("_pct") ? `${v}%` : k === "process" ? String(v).replace("_", " ") : String(v);
const day = (iso: string) => new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });

/** The demo tamper: bump the first number in the summary by a little, as a forger would. */
function tamper(text: string): string {
  return text.replace(/("(?:orders_completed|on_time_pct|months_active)":)(\d+)/, (_m, k, n) => `${k}${Number(n) + 7}`);
}

export default function Verify() {
  const { token = "" } = useParams();
  const root = useRef<HTMLDivElement>(null);
  const [edited, setEdited] = useState<string | null>(null);
  const served = useQuery({ queryKey: ["verify", token], queryFn: () => passport.served(token), retry: false });
  const key = useQuery({ queryKey: ["passport-key"], queryFn: passport.key, staleTime: 3600_000 });

  const text = edited ?? served.data?.payload_text ?? null;
  const valid = useMemo(() => (text && served.data && key.data ? verifyPassport(text, served.data.signature, key.data.public_key) : null),
    [text, served.data, key.data]);
  const p = useMemo(() => { try { return text ? (JSON.parse(text) as Payload) : null; } catch { return null; } }, [text]);
  const expired = p ? new Date(p.expires_at) < new Date() : false;

  useGSAP(() => {
    if (valid === null) return;
    if (valid) gsap.fromTo(".seal", { scale: 2.4, rotate: -25, autoAlpha: 0 }, { scale: 1, rotate: -8, autoAlpha: 1, duration: 0.55, ease: "power4.in", onComplete: () => { gsap.fromTo(".pp-card", { y: 0 }, { y: 4, duration: 0.08, yoyo: true, repeat: 1 }); } });
    else gsap.fromTo(".bad-mark", { scale: 0.5, autoAlpha: 0 }, { scale: 1, autoAlpha: 1, duration: 0.5, ease: "back.out(2)" });
  }, { scope: root, dependencies: [valid, edited] });

  return (
    <div ref={root} className="min-h-dvh bg-paper text-ink">
      <div className="mx-auto grid max-w-xl gap-5 px-5 py-6">
        <header className="flex items-center justify-between">
          <span className="flex items-center gap-2.5"><Mark className="size-9" /><Wordmark size="text-xl" /></span>
          <span className="chip bg-ink/5 text-muted"><Icon name="shield" className="size-4" /> Passport check</span>
        </header>

        {served.isError && <p className="card p-6 text-muted" data-testid="verify-missing">This passport link does not exist.</p>}
        {(served.isLoading || key.isLoading) && <p className="text-muted">Checking the signature…</p>}

        {p && valid !== null && (
          <>
            <div className={`relative overflow-hidden rounded-[1.6rem] p-5 ${valid ? "bg-ok/10" : "bg-bad/10"}`} data-testid="verify-status" data-valid={valid}>
              {valid ? (
                <p className="flex items-center gap-3 text-2xl font-semibold text-ok">
                  <Icon name="check" className="size-7" />
                  <ShinyText text="Signature valid ✓" color="#2F7D4F" shineColor="#BFF2D0" speed={2.4} />
                </p>
              ) : (
                <p className="bad-mark flex items-center gap-3 text-2xl font-semibold text-bad"><Icon name="alert" className="size-7" /> Signature invalid ✗</p>
              )}
              <p className="mt-1 text-sm text-muted">
                {valid ? `Signed by ${p.issuer} with Ed25519, checked here in your browser against its public key.`
                  : "These details were changed after they were signed. Do not rely on them."}
              </p>
              {expired && <p className="mt-2 chip bg-warn/15 text-warn" data-testid="verify-expired">Expired on {day(p.expires_at)}</p>}
            </div>

            <div className="pp-card relative overflow-hidden rounded-[1.6rem] border border-line bg-white p-6 shadow-[0_20px_50px_-30px_rgba(28,24,18,.5)]" data-testid="verify-card">
              {valid && (
                <div className="seal pointer-events-none absolute right-4 top-4 grid size-24 place-items-center rounded-full border-4 border-ok/70 text-center text-[0.65rem] font-bold uppercase leading-tight text-ok/80">
                  Verified<br />SonaSetu<br />Ed25519
                </div>
              )}
              <p className="label">Karigar</p>
              <h1 className="text-3xl">{p.karigar.name}</h1>
              <p className="text-muted">{p.karigar.skills.map((s) => s.replace("_", " ")).join(" · ")}</p>
              {Object.keys(p.summary).length === 0 ? (
                <p className="mt-4 text-muted">The karigar chose to share only their name and skills.</p>
              ) : (
                <dl className="mt-4 grid grid-cols-2 gap-3" data-testid="verify-summary">
                  {Object.entries(p.summary).map(([k, v]) => (
                    <div key={k} className="rounded-2xl bg-paper p-3"><dt className="text-xs text-muted">{LABEL[k] ?? k}</dt><dd className="font-display text-2xl" data-k={k}>{fmt(k, v)}</dd></div>
                  ))}
                </dl>
              )}
              <p className="mt-4 text-xs text-muted">
                For {p.audience.replace("_", " ")} · issued {day(p.issued_at)} · valid until {day(p.expires_at)}
                {p.karigar.synthetic ? " · demo data (synthetic)" : ""}
              </p>
            </div>

            <div className="flex flex-wrap gap-3">
              {edited === null ? (
                <button className="btn-ghost h-11 px-4" onClick={() => setEdited(tamper(served.data!.payload_text))} data-testid="tamper">
                  Try changing a number
                </button>
              ) : (
                <button className="btn-ghost h-11 px-4" onClick={() => setEdited(null)} data-testid="untamper">Show the original</button>
              )}
              <details className="w-full text-xs text-muted">
                <summary className="cursor-pointer">What was signed</summary>
                <pre className="mt-2 overflow-x-auto whitespace-pre-wrap break-all rounded-xl bg-ink/5 p-3 font-mono">{text}</pre>
                <p className="mt-1 break-all font-mono">signature {served.data?.signature}</p>
              </details>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
