// Where the shop's orders are right now, as one bar that GSAP draws segment by segment.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useRef } from "react";

export const GROUPS = [
  { key: "draft", label: "Ready to issue", statuses: ["draft"], color: "#F1D9A6" },
  { key: "out", label: "With karigars", statuses: ["issued", "in_progress"], color: "#D9A441" },
  { key: "back", label: "Back from karigars", statuses: ["returned", "reconciled", "disputed"], color: "#A8761F" },
  { key: "closed", label: "Closed", statuses: ["settled", "cancelled"], color: "#1C1812" },
] as const;

export function StatusBar({ counts }: { counts: Record<string, number> }) {
  const ref = useRef<HTMLDivElement>(null);
  const values = GROUPS.map((g) => g.statuses.reduce((s, st) => s + (counts[st] ?? 0), 0));
  const total = values.reduce((a, b) => a + b, 0) || 1;
  useGSAP(() => {
    gsap.fromTo(".seg", { scaleX: 0 }, { scaleX: 1, transformOrigin: "0% 50%", stagger: 0.12, duration: 0.8, ease: "expo.out" });
  }, { scope: ref, dependencies: [values.join(",")] });
  return (
    <div ref={ref} className="grid gap-4">
      <div className="flex h-4 w-full gap-1 overflow-hidden rounded-full">
        {GROUPS.map((g, i) => values[i] > 0 && (
          <span key={g.key} className="seg block h-full rounded-full" style={{ width: `${(values[i] / total) * 100}%`, background: g.color }} />
        ))}
      </div>
      <ul className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
        {GROUPS.map((g, i) => (
          <li key={g.key} className="flex items-center gap-2">
            <span className="size-3 rounded-full" style={{ background: g.color }} />
            <span className="flex-1 text-muted">{g.label}</span>
            <span className="num font-semibold">{values[i]}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
