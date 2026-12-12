// Public story page "/" (build.md 8.1): one order, A-1042, from counter to refiner to settlement.
// Lenis carries the scroll; GSAP ScrollTrigger drives every section from it.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Mark, Wordmark } from "../../components/AppShell";
import Noise from "../../components/bits/Noise";
import ScrollVelocity from "../../components/bits/ScrollVelocity";
import { Icon } from "../../components/Icon";
import { useOnline } from "../../lib/hooks";
import { useSession } from "../../lib/session";
import { Chain } from "./Chain";
import { Hero } from "./Hero";
import { Journey } from "./Journey";
import { Closing, Footer, Impact, Languages, Modes } from "./More";
import { Problem } from "./Problem";
import { useJump } from "./shared";
import { Slip } from "./Slip";

/** Glass pill: is the app's server reachable right now? (The app keeps working either way.) */
function StatusPill() {
  const online = useOnline();
  const [api, setApi] = useState<boolean | null>(null);
  useEffect(() => {
    let alive = true;
    const check = () => fetch("/api/health").then((r) => alive && setApi(r.ok)).catch(() => alive && setApi(false));
    check();
    const t = setInterval(check, 20_000);
    return () => { alive = false; clearInterval(t); };
  }, [online]);
  const live = online && api;
  return (
    <span className="hidden items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3 py-1.5 text-xs font-medium text-cream/85 backdrop-blur-md sm:inline-flex">
      <span className={`relative size-2 rounded-full ${live ? "bg-[#8fd6a8]" : "bg-gold"}`}>
        <span className={`absolute inset-0 animate-ping rounded-full ${live ? "bg-[#8fd6a8]" : "bg-gold"}`} />
      </span>
      {api === null ? "Checking" : live ? "Server live" : "Offline mode"}
    </span>
  );
}

function Nav({ appHref }: { appHref: string }) {
  const ref = useRef<HTMLElement>(null);
  const jump = useJump();
  useGSAP(() => {
    ScrollTrigger.create({
      start: 80, end: "max",
      onToggle: (st) => ref.current?.classList.toggle("nav-solid", st.isActive),
    });
    gsap.from(ref.current, { y: -30, autoAlpha: 0, duration: 0.8, delay: 0.1 });
  });
  const links = [["How it works", "journey"], ["The ledger", "ledger"], ["Languages", "languages"], ["Impact", "impact"]];
  return (
    <header ref={ref} className="group fixed inset-x-0 top-0 z-50 transition-[background-color,box-shadow] duration-500 [&.nav-solid]:bg-ink/80 [&.nav-solid]:shadow-[0_10px_30px_-20px_rgba(0,0,0,.8)] [&.nav-solid]:backdrop-blur-xl">
      <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-5 py-3 lg:px-10">
        <Link to="/" className="flex items-center gap-3 text-cream">
          <Mark className="size-9" /><Wordmark size="text-2xl" />
          <span className="hidden font-display text-sm text-cream/50 xl:inline">সোনাসেতু</span>
        </Link>
        <nav className="hidden items-center gap-1 lg:flex" aria-label="Sections">
          {links.map(([t, id]) => (
            <button key={id} onClick={() => jump(id)} className="rounded-full px-4 py-2 text-sm font-medium text-cream/75 transition-colors hover:bg-white/10 hover:text-cream">{t}</button>
          ))}
        </nav>
        <div className="flex items-center gap-3">
          <StatusPill />
          <Link to={appHref} className="btn-gold !min-h-[44px] h-11 whitespace-nowrap px-5 text-sm"><span className="hidden sm:inline">Open the app</span><span className="sm:hidden">Open app</span> <Icon name="arrow" className="size-4" /></Link>
        </div>
      </div>
    </header>
  );
}

export default function Story() {
  const session = useSession();
  const appHref = session ? "/j" : "/login";
  useEffect(() => { window.scrollTo(0, 0); const t = setTimeout(() => ScrollTrigger.refresh(), 600); return () => clearTimeout(t); }, []);
  return (
    <div className="relative bg-ink">
      <Noise fixed opacity={0.045} size={1.4} fps={10} blendMode="overlay" zIndex={60} />
      <Nav appHref={appHref} />
      <Hero appHref={appHref} />
      <div className="overflow-hidden border-y border-gold/20 bg-ink py-6 text-gold-soft">
        <ScrollVelocity texts={["ওজন · ತೂಕ · वज़न · weight ·", "issue · make · return · recover · settle ·"]} velocity={40}
          className="px-4 font-display text-[clamp(1.8rem,4vw,3.4rem)] font-semibold" damping={50} stiffness={400} numCopies={6}
          parallaxClassName="py-1" scrollerClassName="gap-8" />
      </div>
      <Problem />
      <Slip />
      <Journey />
      <Chain />
      <Languages />
      <Modes />
      <Impact />
      <Closing appHref={appHref} />
      <Footer />
    </div>
  );
}
