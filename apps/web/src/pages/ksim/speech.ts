// Speech helpers for the karigar simulator (build.md 9.1, 12).
// Server first: Sarvam hears the note and speaks the receipt. Without a Sarvam key the phone's own speech
// services stand in, and the screen says so: Chrome's recogniser (it sends audio to the browser maker's
// service) for what was said, and the device's voices for the receipt.
import { ksim } from "../../lib/api";

export const BCP47: Record<string, string> = { hi: "hi-IN", bn: "bn-IN", kn: "kn-IN", ta: "ta-IN", en: "en-IN" };

type Rec = {
  lang: string; continuous: boolean; interimResults: boolean; maxAlternatives: number;
  onresult: ((e: { resultIndex: number; results: ArrayLike<ArrayLike<{ transcript: string }> & { isFinal: boolean }> }) => void) | null;
  onend: (() => void) | null; onerror: ((e: { error: string }) => void) | null;
  start(): void; stop(): void; abort(): void;
};

function recogniserClass(): (new () => Rec) | null {
  const w = window as unknown as { SpeechRecognition?: new () => Rec; webkitSpeechRecognition?: new () => Rec };
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null;
}

export const deviceCanHear = () => typeof window !== "undefined" && recogniserClass() !== null;
export const deviceCanSpeak = () => typeof window !== "undefined" && "speechSynthesis" in window;

/** Listen alongside the recorder. stop() resolves with whatever the phone heard ("" if nothing). */
export function deviceListen(lang: string) {
  const Cls = recogniserClass();
  if (!Cls) return { stop: async () => "" };
  const rec = new Cls();
  rec.lang = BCP47[lang] ?? lang;
  rec.continuous = true;
  rec.interimResults = false;
  rec.maxAlternatives = 1;
  const parts: string[] = [];
  let ended = false;
  let resolveEnd: () => void = () => {};
  const endP = new Promise<void>((r) => { resolveEnd = r; });
  rec.onresult = (e) => {
    for (let i = e.resultIndex; i < e.results.length; i++) if (e.results[i].isFinal) parts.push(e.results[i][0].transcript);
  };
  rec.onend = () => { ended = true; resolveEnd(); };
  rec.onerror = () => { /* no-speech, network, not-allowed: the server or the typed box takes over */ };
  try { rec.start(); } catch { ended = true; resolveEnd(); }
  return {
    stop: async () => {
      if (!ended) { try { rec.stop(); } catch { /* already stopped */ } }
      await Promise.race([endP, new Promise((r) => setTimeout(r, 2500))]);
      return parts.join(" ").replace(/\s+/g, " ").trim();
    },
  };
}

export type Spoken = { engine: "server" | "device" | "none"; done: Promise<void>; stop: () => void };

/** Play our reply aloud: the server's cached Sarvam audio, else the phone's own voice, else nothing. */
export async function speakMessage(id: string, text: string, lang: string): Promise<Spoken> {
  try {
    const res = await fetch(ksim.audioUrl(id));
    if (res.ok) {
      const url = URL.createObjectURL(await res.blob());
      const audio = new Audio(url);
      const done = new Promise<void>((r) => { audio.onended = () => r(); audio.onerror = () => r(); });
      await audio.play();
      return { engine: "server", done: done.finally(() => URL.revokeObjectURL(url)), stop: () => { audio.pause(); audio.onended?.(new Event("ended")); } };
    }
  } catch { /* offline or blocked: fall through to the device voice */ }
  if (!deviceCanSpeak()) return { engine: "none", done: Promise.resolve(), stop: () => {} };
  const synth = window.speechSynthesis;
  const u = new SpeechSynthesisUtterance(text);
  u.lang = BCP47[lang] ?? lang;
  const voice = synth.getVoices().find((v) => v.lang.replace("_", "-").toLowerCase().startsWith(u.lang.toLowerCase().slice(0, 2)));
  if (voice) u.voice = voice;
  u.rate = 0.95;
  const done = new Promise<void>((r) => {
    u.onend = () => r(); u.onerror = () => r();
    // some systems have no voice for the language and never fire onend: give up after a generous wait
    setTimeout(r, Math.min(20000, 1500 + text.length * 90));
  });
  synth.cancel();
  synth.speak(u);
  return { engine: "device", done, stop: () => synth.cancel() };
}
