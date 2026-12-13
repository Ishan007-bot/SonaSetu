// Vanta backgrounds (build.md 8.1). FOG = molten-gold haze (gold out, login, closing band);
// WAVES = a sheet of molten gold (story hero); NET = gold nodes on ink, shops and karigars as a network
// (Control Room). three + vanta are one lazy chunk; the effect is
// destroyed when the tab is hidden or the block scrolls far away; weak phones and reduced motion
// get a static gradient instead.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { useReducedMotion } from "./reduced";

type Effect = { destroy(): void; resize?(): void };
export type VantaKind = "fog" | "waves" | "net";

const STATIC_BG =
  "radial-gradient(120% 90% at 20% 10%, rgba(217,164,65,.55), transparent 55%)," +
  "radial-gradient(90% 80% at 90% 100%, rgba(168,118,31,.5), transparent 60%), #1C1812";

const OPTIONS: Record<VantaKind, Record<string, unknown>> = {
  fog: {
    highlightColor: 0xd9a441, midtoneColor: 0x8a5a1c, lowlightColor: 0x2a2116, baseColor: 0x1c1812,
    blurFactor: 0.62, speed: 0.9, zoom: 0.85,
  },
  waves: { color: 0x5a3b10, shininess: 46, waveHeight: 14, waveSpeed: 0.55, zoom: 0.92 },
  net: { color: 0xd9a441, backgroundColor: 0x1c1812, points: 9, maxDistance: 21, spacing: 17, showDots: true },
};

async function load(kind: VantaKind) {
  const THREE = await import("three");
  const mod = kind === "fog" ? await import("vanta/dist/vanta.fog.min")
    : kind === "net" ? await import("vanta/dist/vanta.net.min") : await import("vanta/dist/vanta.waves.min");
  return { THREE, make: mod.default };
}

export function VantaBg({ kind = "fog", className = "", children, style }:
  { kind?: VantaKind; className?: string; children?: ReactNode; style?: React.CSSProperties }) {
  const el = useRef<HTMLDivElement>(null);
  const reduced = useReducedMotion();
  const [live, setLive] = useState(false);
  const weak = typeof navigator !== "undefined" && (navigator.hardwareConcurrency ?? 4) <= 2;

  useEffect(() => {
    if (reduced || weak || !el.current) return;
    let effect: Effect | null = null;
    let cancelled = false;
    let onScreen = true;

    const start = async () => {
      if (effect || cancelled || document.hidden || !onScreen || !el.current) return;
      const { THREE, make } = await load(kind);
      if (cancelled || effect || !el.current) return;
      effect = make({ el: el.current, THREE, mouseControls: true, touchControls: true, gyroControls: false, ...OPTIONS[kind] });
      setLive(true);
    };
    const stop = () => { effect?.destroy(); effect = null; setLive(false); };
    const onVisibility = () => (document.hidden ? stop() : start());
    const io = new IntersectionObserver(([e]) => {
      onScreen = e.isIntersecting;
      if (onScreen) void start(); else stop();
    }, { rootMargin: "200px" });
    io.observe(el.current);
    // Vanta sizes its canvas once; when the box grows (data arrives, layout changes), resize it with the box.
    const ro = new ResizeObserver(() => effect?.resize?.());
    ro.observe(el.current);

    start().catch(() => setLive(false));
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      cancelled = true;
      io.disconnect();
      ro.disconnect();
      document.removeEventListener("visibilitychange", onVisibility);
      stop();
    };
  }, [reduced, weak, kind]);

  return (
    <div className={`relative isolate overflow-hidden ${className}`} style={{ background: STATIC_BG, ...style }}>
      <div ref={el} aria-hidden className={`absolute inset-0 -z-10 transition-opacity duration-1000 ${live ? "opacity-100" : "opacity-0"}`} />
      {children}
    </div>
  );
}

export function VantaFog(props: { className?: string; children?: ReactNode }) {
  return <VantaBg kind="fog" {...props} />;
}
