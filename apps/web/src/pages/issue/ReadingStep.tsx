// Reading the scale (build.md 6.1): online, both readers run on the server and the reading is
// accepted only if they agree; otherwise, or offline, the user types what the scale shows.
import { useEffect, useRef, useState } from "react";
import CountUp from "../../components/bits/CountUp";
import { Icon } from "../../components/Icon";
import { api, type ReadResult } from "../../lib/api";
import { deviceId } from "../../lib/db";
import { PURITIES, READING_RE } from "../../lib/gold";
import { ScanLine } from "../../motion/ScanLine";
import type { Capture } from "./CameraCapture";

export interface ReadingChoice { reading: string; purity: number; read: ReadResult | null }

export function ReadingStep({ capture, online, onDone }: {
  capture: Capture; online: boolean; onDone: (r: ReadingChoice) => void;
}) {
  const [phase, setPhase] = useState<"reading" | "agreed" | "manual">(online ? "reading" : "manual");
  const [read, setRead] = useState<ReadResult | null>(null);
  const [typed, setTyped] = useState("");
  const [purity, setPurity] = useState(916);
  const [why, setWhy] = useState<string>(online ? "" : "You are offline. Type the reading; the photo is checked when you are back online.");
  const started = useRef(false);

  useEffect(() => {
    if (!online || started.current) return;
    started.current = true;
    (async () => {
      try {
        const r = await api.readScale(capture.blob, capture.box, await deviceId(), capture.capturedAt);
        setRead(r);
        if (r.agreed && r.reading_g) { setTyped(r.reading_g); setPhase("agreed"); }
        else {
          setTyped(r.reader_a && READING_RE.test(r.reader_a) ? r.reader_a : "");
          setWhy(r.reader_a || r.reader_b
            ? `The two readers did not agree (A: ${r.reader_a ?? "nothing"}, B: ${r.reader_b ?? "nothing"}). Type what the scale shows.`
            : "The display could not be read. Type what the scale shows.");
          setPhase("manual");
        }
      } catch {
        setWhy("The server could not be reached. Type the reading; the photo is checked when you are back online.");
        setPhase("manual");
      }
    })();
  }, [online, capture]);

  const valid = READING_RE.test(typed.trim());

  return (
    <div className="grid gap-5">
      <div className="relative overflow-hidden rounded-[1.4rem] bg-ink">
        <img src={capture.url} alt="The photo of the scale" className="max-h-72 w-full object-contain opacity-90" />
        <ScanLine active={phase === "reading"} />
        <span className={`chip absolute left-3 top-3 ${capture.qr ? "bg-gold text-ink" : "bg-ink/80 text-cream"}`}>
          <Icon name="qr" className="size-4" /> {capture.qr ? "Order card in photo" : "No order card in photo"}
        </span>
      </div>

      {phase === "reading" && (
        <p className="text-center text-lg text-muted" aria-live="polite">Two readers are checking the display…</p>
      )}

      {phase === "agreed" && read && (
        <div className="card p-5 text-center" data-testid="reading-agreed">
          <p className="label">Scale reading</p>
          <p className="num mt-1 font-display text-6xl font-semibold" aria-label={`${read.reading_g} grams`}>
            <CountUp to={Number(read.reading_g)} decimals={read.reading_g!.split(".")[1].length} duration={1.2} trigger="load" /> g
          </p>
          <p className="chip mx-auto mt-3 bg-ok/10 text-ok"><Icon name="check" className="size-4" /> Both readers agree</p>
          <button className="mt-3 text-sm font-semibold text-gold-deep underline underline-offset-4" onClick={() => setPhase("manual")}>
            The scale shows something else
          </button>
        </div>
      )}

      {phase === "manual" && (
        <label className="card grid gap-2 p-5" data-testid="reading-manual">
          <span className="label">Type the reading on the scale</span>
          {why && <span className="text-sm text-warn">{why}</span>}
          <div className="flex items-baseline gap-2">
            <input autoFocus value={typed} onChange={(e) => setTyped(e.target.value.replace(",", "."))}
              inputMode="decimal" placeholder="19.907" data-testid="reading-input" aria-invalid={typed !== "" && !valid}
              className="num w-full rounded-2xl border border-line bg-white px-4 font-display text-4xl outline-none focus:border-gold" />
            <span className="font-display text-3xl">g</span>
          </div>
          {typed !== "" && !valid && <span className="text-sm text-bad">Use the scale's format, for example 19.907 or 0.62.</span>}
        </label>
      )}

      {phase !== "reading" && (
        <>
          <fieldset className="grid gap-2">
            <legend className="label mb-2">Purity (declared)</legend>
            <div className="grid grid-cols-4 gap-2">
              {PURITIES.map((p) => (
                <button key={p.ppt} type="button" onClick={() => setPurity(p.ppt)} aria-pressed={purity === p.ppt}
                  className={`rounded-2xl border px-2 py-2 text-center transition-all ${purity === p.ppt ? "border-ink bg-ink text-gold shadow-lg" : "border-line bg-white/70"}`}>
                  <span className="block font-display text-xl font-semibold">{p.label}</span>
                  <span className="block text-xs opacity-75">{p.ppt}</span>
                </button>
              ))}
            </div>
            <p className="text-sm text-muted">Stored as declared until assayed.</p>
          </fieldset>
          <button className="btn-ink h-14 text-lg" disabled={!valid} data-testid="reading-next"
            onClick={() => onDone({ reading: typed.trim(), purity, read })}>
            Continue <Icon name="arrow" />
          </button>
        </>
      )}
    </div>
  );
}
