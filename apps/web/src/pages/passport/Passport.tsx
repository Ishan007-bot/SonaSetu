// Work Passport, the karigar's side (plan.md screen 8; build.md 5.9, route /passport/:karigarId; M12).
// The card (React Bits SpotlightCard) shows the karigar's own record; three switches decide what a lender may see
// (nothing until they switch it on); "Share" signs exactly that and shows a QR to /verify/:token with its expiry.
import { useGSAP } from "@gsap/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import gsap from "gsap";
import { QRCodeSVG } from "qrcode.react";
import { useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import ClickSpark from "../../components/bits/ClickSpark";
import SpotlightCard from "../../components/bits/SpotlightCard";
import { Mark, Wordmark } from "../../components/AppShell";
import { Icon } from "../../components/Icon";
import { passport, type PassportConsentView } from "../../lib/api";

const SWITCHES: { k: keyof Omit<PassportConsentView, "updated_at">; title: string; text: string }[] = [
  { k: "share_volume", title: "How much I have worked", text: "orders completed, months active, number of shops" },
  { k: "share_ontime", title: "On time", text: "share of orders returned by the due date" },
  { k: "share_wastage", title: "Gold loss", text: "my median loss next to the usual for this work" },
];

export default function Passport() {
  const { karigarId = "" } = useParams();
  const qc = useQueryClient();
  const root = useRef<HTMLDivElement>(null);
  const [days, setDays] = useState(7);
  const [audience, setAudience] = useState("lender");
  const card = useQuery({ queryKey: ["passport", karigarId], queryFn: () => passport.card(karigarId) });
  const toggle = useMutation({
    mutationFn: (c: Partial<PassportConsentView>) => passport.consent(karigarId, c),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["passport", karigarId] }),
  });
  const share = useMutation({ mutationFn: () => passport.share(karigarId, audience, days),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["passport", karigarId] }) });

  useGSAP(() => {
    gsap.from(".pp-in", { autoAlpha: 0, y: 24, stagger: 0.08, duration: 0.7, ease: "power3.out" });
  }, { scope: root, dependencies: [card.data?.karigar_id] });
  useGSAP(() => {
    if (share.data) gsap.fromTo(".pp-qr", { scale: 0.6, rotate: -6, autoAlpha: 0 }, { scale: 1, rotate: 0, autoAlpha: 1, duration: 0.8, ease: "back.out(1.8)" });
  }, { scope: root, dependencies: [share.data?.token] });

  if (card.isLoading) return <div className="min-h-dvh bg-ink p-6 text-cream/70">Loading…</div>;
  if (!card.data) return <div className="min-h-dvh bg-ink p-6 text-cream">Karigar not found.</div>;
  const d = card.data;
  const s = d.summary;
  const on = d.consent;
  const url = share.data ? `${window.location.origin}${share.data.verify_path}` : null;
  const anyOn = on.share_volume || on.share_ontime || on.share_wastage;

  return (
    <div ref={root} className="min-h-dvh bg-ink text-cream">
      <div className="mx-auto grid max-w-5xl gap-6 px-5 py-6 lg:px-8">
        <header className="flex items-center justify-between">
          <Link to="/login" className="flex items-center gap-2.5"><Mark className="size-9" /><Wordmark size="text-xl" /></Link>
          <span className="chip bg-white/10 text-cream/80"><Icon name="shield" className="size-4 text-gold" /> Work Passport</span>
        </header>

        <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
          <SpotlightCard theme="dark" spotlightColor="rgba(217,164,65,0.45)" intensity={0.45} className="pp-in !rounded-[1.8rem] !border-gold/30 !bg-[#221d15]">
            <div className="grid gap-5 p-6" data-testid="passport-card">
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="label !text-gold-soft/70">Karigar</p>
                  <h1 className="text-4xl text-cream">{d.name}</h1>
                  <p className="text-cream/60">{d.skills.map((x) => x.replace("_", " ")).join(" · ")}</p>
                </div>
                <span className="grid size-14 place-items-center rounded-2xl bg-gold/15 text-gold"><Icon name="user" className="size-7" /></span>
              </div>
              <dl className="grid grid-cols-2 gap-3">
                {[
                  ["Orders completed", `${s.orders_completed}`], ["Months active", `${s.months_active}`],
                  ["Shops", `${s.shops_worked_with}`], ["On time", s.on_time_pct === null ? "–" : `${s.on_time_pct}%`],
                  ["My median loss", s.median_wastage_pct ? `${s.median_wastage_pct}%` : "–"],
                  [`Usual for ${s.process?.replace("_", " ") ?? "this work"}`, s.process_median_wastage_pct ? `${s.process_median_wastage_pct}%` : "–"],
                ].map(([k, v]) => (
                  <div key={k} className="rounded-2xl bg-white/5 p-3"><dt className="text-xs text-cream/55">{k}</dt><dd className="font-display text-2xl text-gold">{v}</dd></div>
                ))}
              </dl>
              <p className="text-xs text-cream/45">From the SonaSetu ledger across every shop.{d.synthetic ? " Demo data (synthetic)." : ""}</p>
            </div>
          </SpotlightCard>

          <section className="grid gap-4">
            <div className="pp-in grid gap-2">
              <h2 className="text-2xl text-cream">What a lender may see</h2>
              <p className="text-sm text-cream/60">Nothing is shared until you switch it on. Your name and skills are always on the card.</p>
              {SWITCHES.map((w) => (
                <button key={w.k} onClick={() => toggle.mutate({ [w.k]: !on[w.k] })} role="switch" aria-checked={on[w.k]}
                  data-testid={`consent-${w.k}`} className="flex items-center gap-4 rounded-2xl border border-white/10 bg-white/5 p-4 text-left hover:border-gold/40">
                  <span className="flex-1"><span className="block font-semibold">{w.title}</span><span className="block text-sm text-cream/60">{w.text}</span></span>
                  <span className={`relative h-7 w-12 rounded-full transition-colors ${on[w.k] ? "bg-gold" : "bg-white/20"}`}>
                    <span className={`absolute top-1 size-5 rounded-full bg-ink transition-all ${on[w.k] ? "left-6" : "left-1"}`} />
                  </span>
                </button>
              ))}
            </div>

            <div className="pp-in grid gap-3 rounded-2xl border border-white/10 bg-white/5 p-4">
              <div className="grid grid-cols-2 gap-3">
                <label className="grid gap-1 text-sm text-cream/60">For
                  <select value={audience} onChange={(e) => setAudience(e.target.value)} className="h-11 rounded-xl bg-ink px-3 text-cream">
                    <option value="lender">a lender</option><option value="pm_vishwakarma">PM Vishwakarma helper</option><option value="jeweller">a new jeweller</option>
                  </select>
                </label>
                <label className="grid gap-1 text-sm text-cream/60">Valid for
                  <select value={days} onChange={(e) => setDays(Number(e.target.value))} className="h-11 rounded-xl bg-ink px-3 text-cream">
                    <option value={1}>1 day</option><option value={7}>7 days</option><option value={30}>30 days</option>
                  </select>
                </label>
              </div>
              <ClickSpark sparkColor="#D9A441" sparkCount={12} sparkRadius={26}>
                <button className="btn-gold h-13 w-full text-lg" onClick={() => share.mutate()} disabled={share.isPending} data-testid="share">
                  <Icon name="qr" /> {anyOn ? "Sign and share" : "Share name and skills only"}
                </button>
              </ClickSpark>
            </div>

            {url && share.data && (
              <div className="pp-qr grid justify-items-center gap-3 rounded-[1.6rem] bg-cream p-5 text-ink" data-testid="share-qr" data-url={url}>
                <QRCodeSVG value={url} size={200} bgColor="#F6EFE2" fgColor="#1C1812" level="M" />
                <p className="text-center text-sm">Scan to check the signature · valid until {new Date(share.data.expires_at).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}</p>
                <a href={url} target="_blank" rel="noreferrer" className="break-all text-center font-mono text-xs text-gold-deep underline" data-testid="verify-link">{url}</a>
              </div>
            )}
          </section>
        </div>
      </div>
    </div>
  );
}
