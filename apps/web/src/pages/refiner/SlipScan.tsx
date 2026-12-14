// The slip as the machine read it (M10): the photo, a gold scan line while OCR runs, then every OCR line boxed in
// reading order (GSAP stagger), and the line a field came from lit when that field is focused on the form.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useRef } from "react";
import { ScanLine } from "../../motion/ScanLine";
import type { OcrLine, SlipField, SlipFields } from "../../lib/api";

/** Which OCR line holds a field's value: the first line whose digits/words contain it. */
export function lineFor(lines: OcrLine[], field: SlipField, fields: SlipFields): number {
  const v = fields[field];
  if (v == null || v === "") return -1;
  const squash = (s: string) => s.replace(/[\s|:]/g, "").toLowerCase();
  let needles: string[];
  if (field === "gross_weight_g" || field === "fine_weight_g") needles = [Number(v).toFixed(3)];
  else if (field === "fineness_ppt") needles = [String(Number(v))];
  else if (field === "date" || field === "period_start" || field === "period_end") {
    const [y, m, d] = String(v).split("-");
    const mon = new Date(`${v}T00:00:00`).toLocaleString("en", { month: "short" }).toLowerCase();
    needles = [`${d}-${m}-${y}`, `${d}/${m}/${y}`, `${d}${mon}${y}`, `${+d}${mon}${y}`];
  } else needles = [String(v)];
  const ns = needles.map(squash);
  return lines.findIndex((l) => ns.some((n) => squash(l.text).includes(n)));
}

export function SlipScan({ src, lines, reading, focus }: {
  src: string; lines: OcrLine[]; reading: boolean; focus: number;
}) {
  const box = useRef<HTMLDivElement>(null);
  useGSAP(() => {
    if (!lines.length) return;
    gsap.fromTo(".ocr-box", { autoAlpha: 0, scaleX: 0 }, {
      autoAlpha: 1, scaleX: 1, transformOrigin: "0% 50%", duration: 0.35, ease: "power2.out",
      stagger: { each: 0.035, from: "start" },
    });
  }, { scope: box, dependencies: [lines.length] });
  useGSAP(() => {
    if (focus < 0) return;
    gsap.fromTo(`.ocr-box[data-i="${focus}"]`, { scale: 1.12 }, { scale: 1, duration: 0.5, ease: "back.out(3)" });
  }, { scope: box, dependencies: [focus] });

  return (
    <div ref={box} className="relative overflow-hidden rounded-2xl bg-ink shadow-2xl" data-testid="slip-scan">
      <img src={src} alt="Refiner slip" className="block h-auto w-full select-none" draggable={false} />
      <ScanLine active={reading} />
      {lines.map((l, i) => (
        <span key={i} data-i={i} aria-hidden
          className={`ocr-box absolute rounded-[3px] border transition-colors duration-300 ${i === focus
            ? "border-gold bg-gold/35 shadow-[0_0_0_3px_rgba(217,164,65,.35)]" : "border-gold/60 bg-gold/10"}`}
          style={{ left: `${l.box[0] * 100}%`, top: `${l.box[1] * 100}%`, width: `${l.box[2] * 100}%`, height: `${l.box[3] * 100}%` }} />
      ))}
      {!reading && lines.length > 0 && (
        <span className="absolute bottom-3 left-3 rounded-full bg-ink/80 px-3 py-1 text-xs text-cream/80 backdrop-blur">
          {lines.length} lines read
        </span>
      )}
    </div>
  );
}
