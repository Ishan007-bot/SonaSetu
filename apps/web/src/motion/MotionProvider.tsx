// One scroll clock for the whole app: Lenis smooth scrolling driven by GSAP's ticker, with
// ScrollTrigger updated on every Lenis scroll (build.md 8.1).
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { ReactLenis, type LenisRef } from "lenis/react";
import { useEffect, useRef, type ReactNode } from "react";
import { useReducedMotion } from "./reduced";

gsap.registerPlugin(useGSAP, ScrollTrigger);
gsap.defaults({ ease: "power3.out", duration: 0.6 });

export function MotionProvider({ children }: { children: ReactNode }) {
  const reduced = useReducedMotion();
  const lenisRef = useRef<LenisRef>(null);

  useEffect(() => {
    gsap.globalTimeline.timeScale(reduced ? 20 : 1); // reduced: animations jump to their end
    if (reduced) return;
    const tick = (time: number) => lenisRef.current?.lenis?.raf(time * 1000);
    gsap.ticker.add(tick);
    gsap.ticker.lagSmoothing(0);
    const lenis = lenisRef.current?.lenis;
    lenis?.on("scroll", ScrollTrigger.update);
    return () => {
      gsap.ticker.remove(tick);
      lenis?.off("scroll", ScrollTrigger.update);
    };
  }, [reduced]);

  if (reduced) return <>{children}</>;
  return (
    <>
      <ReactLenis root ref={lenisRef} options={{ autoRaf: false, lerp: 0.11, smoothWheel: true }} />
      {children}
    </>
  );
}
