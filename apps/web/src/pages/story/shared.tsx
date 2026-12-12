// Small pieces shared by the story page sections.
import { useLenis } from "lenis/react";
import type { ReactNode } from "react";
import { reducedMotion } from "../../motion/reduced";

/** Smooth jump to a section (Lenis), or a plain jump when motion is reduced. */
export function useJump() {
  const lenis = useLenis();
  return (id: string) => {
    const el = document.getElementById(id);
    if (!el) return;
    if (lenis && !reducedMotion()) lenis.scrollTo(el, { offset: -72, duration: 1.4 });
    else el.scrollIntoView();
  };
}

/** Section label in the style "§ 01  The problem". */
export function Eyebrow({ n, children, dark = false }: { n: string; children: ReactNode; dark?: boolean }) {
  return (
    <p className={`flex items-center gap-3 text-sm font-semibold uppercase tracking-[0.18em] ${dark ? "text-gold-soft/70" : "text-gold-deep"}`}>
      <span className="font-display text-base normal-case tracking-normal">§ {n}</span>
      <span className={`h-px w-10 ${dark ? "bg-gold-soft/40" : "bg-gold-deep/40"}`} />
      {children}
    </p>
  );
}

/** A believable-looking fingerprint for illustrations (not a real ledger hash). */
export function fakeHash(seed: number, len = 64) {
  let x = seed * 2654435761 % 4294967296;
  let out = "";
  while (out.length < len) {
    x = (x * 1664525 + 1013904223) % 4294967296;
    out += x.toString(16).padStart(8, "0");
  }
  return out.slice(0, len);
}
