// Microphone recording for voice notes (build.md 6.4: browser MediaRecorder, webm/opus).
// The waveform is the real microphone level: an AnalyserNode feeds 28 bars moved with gsap.quickTo,
// so what the speaker sees is what is being captured. Idle bars breathe slowly.
import { useGSAP } from "@gsap/react";
import gsap from "gsap";
import { useCallback, useEffect, useRef, useState } from "react";

export const MAX_SECONDS = 25;
const BARS = 28;

export type RecState = "idle" | "asking" | "recording" | "denied" | "unsupported";

export function useRecorder(onDone: (blob: Blob, seconds: number) => void) {
  const [state, setState] = useState<RecState>(() =>
    typeof window !== "undefined" && "MediaRecorder" in window && navigator.mediaDevices ? "idle" : "unsupported");
  const [seconds, setSeconds] = useState(0);
  const level = useRef<Uint8Array | null>(null);
  const rec = useRef<{ mr: MediaRecorder; stream: MediaStream; ctx: AudioContext; an: AnalyserNode; t0: number; timer: number } | null>(null);
  const done = useRef(onDone);
  done.current = onDone;

  const stop = useCallback(() => {
    const r = rec.current;
    if (r && r.mr.state !== "inactive") r.mr.stop();
  }, []);

  const start = useCallback(async () => {
    if (rec.current) return;
    setState("asking");
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch {
      setState("denied");
      return;
    }
    const type = ["audio/webm;codecs=opus", "audio/webm", "audio/ogg;codecs=opus", "audio/mp4"].find((t) => MediaRecorder.isTypeSupported(t));
    const mr = new MediaRecorder(stream, type ? { mimeType: type } : undefined);
    const ctx = new AudioContext();
    const an = ctx.createAnalyser();
    an.fftSize = 128;
    ctx.createMediaStreamSource(stream).connect(an);
    level.current = new Uint8Array(an.frequencyBinCount);
    const chunks: Blob[] = [];
    mr.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    const t0 = performance.now();
    mr.onstop = () => {
      const r = rec.current!;
      clearInterval(r.timer);
      r.stream.getTracks().forEach((t) => t.stop());
      void r.ctx.close();
      rec.current = null;
      level.current = null;
      setState("idle");
      const secs = (performance.now() - t0) / 1000;
      if (secs >= 0.6) done.current(new Blob(chunks, { type: mr.mimeType || "audio/webm" }), secs);
    };
    const timer = window.setInterval(() => {
      const s = (performance.now() - t0) / 1000;
      setSeconds(s);
      if (s >= MAX_SECONDS) mr.stop();
    }, 100);
    rec.current = { mr, stream, ctx, an, t0, timer };
    mr.start(250);
    setSeconds(0);
    setState("recording");
  }, []);

  useEffect(() => () => { // leaving the page mid-recording releases the microphone
    const r = rec.current;
    if (r) { r.mr.onstop = null; clearInterval(r.timer); r.stream.getTracks().forEach((t) => t.stop()); void r.ctx.close(); }
  }, []);

  const sample = useCallback(() => {
    const r = rec.current;
    if (!r || !level.current) return null;
    r.an.getByteFrequencyData(level.current as Uint8Array<ArrayBuffer>);
    return level.current;
  }, []);

  return { state, seconds, start, stop, sample };
}

/** Gold bars that follow the microphone; when idle they breathe. */
export function Waveform({ active, sample, className = "" }: { active: boolean; sample: () => Uint8Array | null; className?: string }) {
  const box = useRef<HTMLDivElement>(null);
  useGSAP(() => {
    const bars = gsap.utils.toArray<HTMLElement>(".wbar");
    if (!active) {
      gsap.to(bars, { scaleY: (i) => 0.12 + 0.1 * Math.sin(i / 2), duration: 0.6, ease: "sine.inOut" });
      const idle = gsap.to(bars, { scaleY: "+=0.08", duration: 1.2, ease: "sine.inOut", yoyo: true, repeat: -1, stagger: { each: 0.06, from: "center" } });
      return () => idle.kill();
    }
    const setters = bars.map((b) => gsap.quickTo(b, "scaleY", { duration: 0.12, ease: "power2.out" }));
    const tick = () => {
      const d = sample();
      if (!d) return;
      setters.forEach((set, i) => {
        const k = Math.floor(((i < BARS / 2 ? BARS / 2 - i : i - BARS / 2) / (BARS / 2)) * (d.length * 0.6));
        set(Math.max(0.08, Math.min(1, d[k] / 200)));
      });
    };
    gsap.ticker.add(tick);
    return () => gsap.ticker.remove(tick);
  }, { scope: box, dependencies: [active] });

  return (
    <div ref={box} aria-hidden className={`flex h-24 items-center justify-center gap-[5px] ${className}`}>
      {Array.from({ length: BARS }, (_, i) => (
        <span key={i} className="wbar h-full w-[5px] origin-center rounded-full bg-gradient-to-b from-gold-soft via-gold to-gold-deep" style={{ transform: "scaleY(0.15)" }} />
      ))}
    </div>
  );
}
