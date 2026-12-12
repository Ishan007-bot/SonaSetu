// Route change: the new page rises into place like a ledger page turned over.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { ScrollTrigger } from "gsap/ScrollTrigger";
import { useRef, type ReactNode } from "react";
import { useLocation } from "react-router-dom";

export function PageTransition({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const { pathname } = useLocation();
  useGSAP(() => {
    window.scrollTo(0, 0);
    gsap.fromTo(ref.current, { autoAlpha: 0, y: 22, filter: "blur(4px)" },
      { autoAlpha: 1, y: 0, filter: "blur(0px)", duration: 0.55, clearProps: "filter,transform",
        onComplete: () => ScrollTrigger.refresh() });
  }, { dependencies: [pathname], scope: ref });
  return <div ref={ref}>{children}</div>;
}
