// Jeweller shell (build.md 8.1 "Two layouts, one app").
// Phone: sticky header + bottom tab bar. Laptop: fixed sidebar with navigation, sync status and the
// live state of the shop's ledger chain, plus a top bar with the page's primary action.
import { useGSAP } from "@gsap/react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import gsap from "gsap";
import { useCallback, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { Link, NavLink, useLocation, useNavigate } from "react-router-dom";
import { api } from "../lib/api";
import { useOutboxSync } from "../lib/hooks";
import { useDesktop } from "../lib/media";
import { signOut, useSession } from "../lib/session";
import { PageTransition } from "../motion/PageTransition";
import { setReducedMotion, useReducedMotion } from "../motion/reduced";
import GradientText from "./bits/GradientText";
import Noise from "./bits/Noise";
import ShinyText from "./bits/ShinyText";
import StarBorder from "./bits/StarBorder";
import { Icon } from "./Icon";

export function Wordmark({ size = "text-2xl" }: { size?: string }) {
  return (
    <GradientText colors={["#a8761f", "#d9a441", "#f1d9a6", "#d9a441", "#a8761f"]} animationSpeed={7}
      variant="flow" className={`!justify-start font-display font-semibold ${size}`}>
      SonaSetu
    </GradientText>
  );
}

/** The bridge mark: two pillars and an arc of gold. */
export function Mark({ className = "size-9" }: { className?: string }) {
  return (
    <svg viewBox="0 0 40 40" className={className} aria-hidden>
      <rect width="40" height="40" rx="12" fill="#1C1812" />
      <path d="M8 28c3-9 8-13 12-13s9 4 12 13" fill="none" stroke="#D9A441" strokeWidth="3" strokeLinecap="round" />
      <path d="M12 28v-4M28 28v-4M20 15v13" stroke="#F1D9A6" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

function useSync() {
  const qc = useQueryClient();
  const onSynced = useCallback(() => void qc.invalidateQueries(), [qc]);
  return useOutboxSync(onSynced);
}

/** compact (phone header): icon plus the waiting count only; the full words stay for screen readers. */
function SyncChip({ compact = false }: { compact?: boolean }) {
  const { t } = useTranslation();
  const { online, pending, syncing } = useSync();
  const ref = useRef<HTMLAnchorElement>(null);
  const prev = useRef(pending);

  useGSAP(() => {
    if (prev.current !== pending) gsap.fromTo(ref.current, { scale: 0.85 }, { scale: 1, duration: 0.5, ease: "back.out(3)" });
    prev.current = pending;
  }, { dependencies: [pending, online] });

  const tone = !online ? "bg-ink text-cream" : pending ? "bg-gold-soft text-ink" : "bg-ok/10 text-ok";
  return (
    <NavLink ref={ref} to="/j/outbox" className={`chip min-h-[40px] ${tone}`} aria-live="polite"
      data-testid="sync-chip" data-pending={pending} data-online={online}>
      <span className="relative grid size-4 place-items-center">
        {(pending > 0 || !online) && <span className="absolute inset-0 animate-ping rounded-full bg-current opacity-30" />}
        <Icon name={!online ? "cloud-off" : pending ? "clock" : "check"} className="size-4" />
      </span>
      {compact ? (
        <>
          {pending > 0 && <span className="num text-sm font-semibold">{pending}</span>}
          <span className="sr-only">{pending > 0 ? t("sync.waiting", { count: pending }) : online ? t("sync.allSealed") : t("sync.offline")}</span>
        </>
      ) : pending > 0 ? (
        <ShinyText text={(!online ? `${t("sync.offline")} · ` : "") + t("sync.waiting", { count: pending })}
          color="currentColor" shineColor="#ffffff" speed={syncing ? 1.2 : 2.6} />
      ) : (
        <span>{online ? t("sync.allSealed") : t("sync.offline")}</span>
      )}
    </NavLink>
  );
}

const TABS = [
  { to: "/j", key: "home", icon: "home", hint: "Gold out, orders, due dates" },
  { to: "/j/issue", key: "issue", icon: "scale", hint: "Weigh and seal gold" },
  { to: "/j/return", key: "return", icon: "down", hint: "Piece back, wastage checked" },
  { to: "/j/compliance", key: "compliance", icon: "doc", hint: "Challans and ITC-04" },
  { to: "/j/voice", key: "voice", icon: "mic", hint: "Voice notes, any language" },
  { to: "/j/outbox", key: "outbox", icon: "sync", hint: "Waiting to sync" },
] as const;

function useActiveTab() {
  const { pathname } = useLocation();
  const ret = pathname === "/j/return" || /^\/j\/orders\/[^/]+\/return$/.test(pathname);
  return TABS.findIndex((tab) => (tab.to === "/j/return" ? ret
    : tab.to === "/j" ? pathname === "/j" || (pathname.startsWith("/j/orders") && !ret) : pathname.startsWith(tab.to)));
}

/** A pill that slides (elastic) to the active item: one ink "page marker" for the whole app. */
function useSlidingPill(active: number, axis: "x" | "y") {
  const nav = useRef<HTMLElement>(null);
  const pill = useRef<HTMLSpanElement>(null);
  const [ready, setReady] = useState(false);
  useLayoutEffect(() => {
    const target = nav.current?.querySelectorAll<HTMLElement>("[data-tab]")[active];
    if (!pill.current) return;
    if (!target) { gsap.to(pill.current, { autoAlpha: 0, duration: 0.2 }); return; }
    const vars = axis === "x"
      ? { x: target.offsetLeft, width: target.offsetWidth }
      : { y: target.offsetTop, height: target.offsetHeight };
    gsap.to(pill.current, { ...vars, autoAlpha: 1, duration: ready ? 0.6 : 0, ease: "elastic.out(1, 0.75)" });
    setReady(true);
  }, [active]); // eslint-disable-line react-hooks/exhaustive-deps
  return { nav, pill };
}

function BottomNav() {
  const { t } = useTranslation();
  const active = useActiveTab();
  const { nav, pill } = useSlidingPill(active, "x");
  return (
    <nav ref={nav} aria-label="Main" className="fixed inset-x-0 bottom-0 z-40 mx-auto flex max-w-xl gap-1 border-t border-line bg-cream/90 px-3 pb-[max(env(safe-area-inset-bottom),0.5rem)] pt-2 backdrop-blur-md">
      <span ref={pill} aria-hidden className="invisible absolute top-2 left-0 h-[52px] rounded-2xl bg-ink" />
      {TABS.map((tab, i) => (
        <NavLink key={tab.to} to={tab.to} end={tab.to === "/j"} data-tab
          className={`relative z-10 flex h-[52px] flex-1 flex-col items-center justify-center rounded-2xl text-xs font-semibold transition-colors ${i === active ? "text-gold" : "text-muted"}`}>
          <Icon name={tab.icon} className="size-5" />
          {t(tab.key === "issue" ? "nav.issueShort" : `nav.${tab.key}`)}
        </NavLink>
      ))}
    </nav>
  );
}

/** Live state of the shop's hash chain: the jeweller always sees that the record is intact. */
function ChainStatus({ shopId }: { shopId: string }) {
  const v = useQuery({ queryKey: ["verify", shopId], queryFn: () => api.verify(shopId), refetchInterval: 30_000 });
  const ok = v.data?.ok;
  const ref = useRef<HTMLDivElement>(null);
  useGSAP(() => {
    gsap.fromTo(".link-dot", { scale: 0.4, opacity: 0.3 },
      { scale: 1, opacity: 1, stagger: { each: 0.12, repeat: -1, yoyo: true }, duration: 0.6, ease: "sine.inOut" });
  }, { scope: ref });
  return (
    <div ref={ref} className="rounded-2xl border border-white/10 bg-white/[0.04] p-4">
      <p className="text-xs font-semibold uppercase tracking-[0.14em] text-cream/50">Ledger chain</p>
      <div className="mt-2 flex items-center gap-2">
        <Icon name="shield" className={`size-5 ${ok === false ? "text-bad" : "text-gold"}`} />
        <span className="font-semibold">{v.isLoading ? "Checking…" : ok ? "Intact" : ok === false ? `Broken at #${v.data?.broken_at_seq}` : "Offline"}</span>
      </div>
      <div className="mt-3 flex items-center gap-1" aria-hidden>
        {Array.from({ length: 7 }).map((_, i) => (
          <span key={i} className="flex items-center gap-1">
            <span className={`link-dot block size-2.5 rounded-[3px] ${ok === false && i > 3 ? "bg-bad" : "bg-gold"}`} />
            {i < 6 && <span className="block h-px w-3 bg-gold/40" />}
          </span>
        ))}
      </div>
      <p className="mt-2 text-xs text-cream/55">{v.data?.count ?? 0} sealed entries · checked every 30 s</p>
    </div>
  );
}

function Sidebar() {
  const { t } = useTranslation();
  const session = useSession()!;
  const navigate = useNavigate();
  const reduced = useReducedMotion();
  const active = useActiveTab();
  const { nav, pill } = useSlidingPill(active, "y");
  return (
    <aside data-lenis-prevent className="fixed inset-y-0 left-0 z-40 overscroll-contain flex w-[17rem] flex-col gap-4 overflow-y-auto overflow-x-hidden bg-ink px-5 py-6 text-cream">
      <div aria-hidden className="pointer-events-none absolute -left-24 -top-24 size-72 rounded-full bg-gold/15 blur-3xl" />
      <Link to="/" className="relative flex items-center gap-3">
        <Mark className="size-10" />
        <span><Wordmark size="text-2xl" /><span className="block text-xs text-cream/50">Gold job-work ledger</span></span>
      </Link>

      <div className="relative rounded-2xl bg-white/[0.06] p-3">
        <p className="text-xs text-cream/50">Signed in to</p>
        <p className="truncate font-semibold" data-testid="shop-name">{session.shopName}</p>
        <p className="text-xs text-cream/50">Jeweller · {session.phone}</p>
      </div>

      <nav ref={nav} aria-label="Main" className="relative grid gap-1">
        <span ref={pill} aria-hidden className="invisible absolute left-0 top-0 w-full rounded-2xl bg-gold" />
        {TABS.map((tab, i) => (
          <NavLink key={tab.to} to={tab.to} end={tab.to === "/j"} data-tab
            className={`relative z-10 flex items-center gap-3 rounded-2xl px-3 py-3 transition-colors ${i === active ? "text-ink" : "text-cream/75 hover:text-cream"}`}>
            <Icon name={tab.icon} className="size-5" />
            <span>
              <span className="block font-semibold">{t(`nav.${tab.key}`)}</span>
              <span className={`block text-xs ${i === active ? "text-ink/70" : "text-cream/45"}`}>{tab.hint}</span>
            </span>
          </NavLink>
        ))}
      </nav>

      <div className="relative mt-auto grid gap-2">
        <Link to="/control" className="flex items-center gap-3 rounded-2xl border border-gold/40 bg-gold/10 px-3 py-3 text-cream hover:bg-gold/20" data-testid="open-control">
          <Icon name="grid" className="size-5 text-gold" />
          <span><span className="block font-semibold">Control Room</span><span className="block text-xs text-cream/50">Agents live, for the jury</span></span>
        </Link>
        <Link to="/k-sim" className="flex items-center gap-3 rounded-2xl border border-white/15 px-3 py-3 text-cream hover:bg-white/10" data-testid="open-ksim">
          <Icon name="phone" className="size-5 text-gold" />
          <span><span className="block font-semibold">Karigar phone</span><span className="block text-xs text-cream/50">Voice-note simulator</span></span>
        </Link>
        <Link to="/refiner" className="flex items-center gap-3 rounded-2xl border border-white/15 px-3 py-3 text-cream hover:bg-white/10" data-testid="open-refiner">
          <Icon name="scale" className="size-5 text-gold" />
          <span><span className="block font-semibold">Refiner</span><span className="block text-xs text-cream/50">Melt slips and gold shares</span></span>
        </Link>
        <button className="btn h-11 w-full border border-white/15 text-sm text-cream/80 hover:bg-white/10" data-testid="back-to-login"
          onClick={() => { signOut(); navigate("/login"); }}>
          <Icon name="logout" className="size-4" /> Back to sign-in
        </button>
        <ChainStatus shopId={session.shopId} />
        <div className="flex items-center gap-2">
          <button className="btn h-11 flex-1 border border-white/15 text-sm text-cream/80 hover:bg-white/10"
            aria-label={reduced ? "Turn animations on" : "Reduce animations"} onClick={() => setReducedMotion(!reduced)}>
            <Icon name={reduced ? "motion-off" : "motion"} className="size-4" /> {reduced ? "Motion off" : "Motion on"}
          </button>
          <button className="grid size-11 place-items-center rounded-full border border-white/15 text-cream/80 hover:bg-white/10"
            aria-label="Sign out" onClick={() => { signOut(); navigate("/login"); }}>
            <Icon name="logout" className="size-4" />
          </button>
        </div>
      </div>
    </aside>
  );
}

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

function TopBar() {
  const { pathname } = useLocation();
  const today = new Date().toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" });
  return (
    <header className="sticky top-0 z-30 overflow-x-clip border-b border-line/70 bg-cream/80 backdrop-blur-md">
      <div className="mx-auto flex max-w-[78rem] items-center justify-between gap-4 px-8 py-3">
        <div>
          <p className="font-display text-xl">{greeting()}</p>
          <p className="text-sm text-muted">{today}</p>
        </div>
        <div className="flex items-center gap-3">
          <SyncChip />
          {!pathname.startsWith("/j/issue") && (
            <StarBorder as={Link} to="/j/issue" color="#D9A441" theme="dark" radius={999} thickness={1.5}
              backgroundColor="#1C1812" textColor="#FAF6EE" className="!min-h-[44px]">
              <span className="flex items-center gap-2 px-2 font-semibold"><Icon name="scale" className="size-5 text-gold" /> Issue gold</span>
            </StarBorder>
          )}
        </div>
      </div>
    </header>
  );
}

function PhoneHeader() {
  const session = useSession();
  const navigate = useNavigate();
  const reduced = useReducedMotion();
  return (
    <header className="sticky top-0 z-30 border-b border-line/70 bg-cream/85 backdrop-blur-md">
      <div className="mx-auto flex max-w-xl items-center justify-between gap-3 px-4 py-2.5">
        <Link to="/j" className="flex min-w-0 items-center gap-2.5">
          <Mark className="size-9 shrink-0" />
          <span className="min-w-0">
            <Wordmark size="text-xl" />
            <span className="block truncate text-xs text-muted" data-testid="shop-name">{session?.shopName}</span>
          </span>
        </Link>
        <div className="flex shrink-0 items-center">
          <SyncChip compact />
          <Link to="/k-sim" className="grid size-10 place-items-center rounded-full text-muted hover:bg-white" aria-label="Karigar phone">
            <Icon name="phone" className="size-5" />
          </Link>
          <Link to="/control" className="grid size-10 place-items-center rounded-full text-muted hover:bg-white" aria-label="Control Room">
            <Icon name="grid" className="size-5" />
          </Link>
          <button className="grid size-10 place-items-center rounded-full text-muted hover:bg-white"
            aria-label={reduced ? "Turn animations on" : "Reduce animations"} title={reduced ? "Animations off" : "Animations on"}
            onClick={() => setReducedMotion(!reduced)}>
            <Icon name={reduced ? "motion-off" : "motion"} className="size-5" />
          </button>
          <button className="grid size-10 place-items-center rounded-full text-muted hover:bg-white" aria-label="Sign out"
            onClick={() => { signOut(); navigate("/login"); }}>
            <Icon name="logout" className="size-5" />
          </button>
        </div>
      </div>
    </header>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const desktop = useDesktop();
  return (
    <div className="relative min-h-dvh">
      <Noise fixed opacity={0.05} size={1.4} fps={10} blendMode="multiply" zIndex={0} />
      {desktop ? (
        <>
          <Sidebar />
          <div className="pl-[17rem]">
            <TopBar />
            <main className="relative z-10 mx-auto max-w-[78rem] px-8 pb-16 pt-6">
              <PageTransition>{children}</PageTransition>
            </main>
          </div>
        </>
      ) : (
        <>
          <PhoneHeader />
          <main className="relative z-10 mx-auto max-w-xl px-4 pb-32 pt-4">
            <PageTransition>{children}</PageTransition>
          </main>
          <BottomNav />
        </>
      )}
    </div>
  );
}
