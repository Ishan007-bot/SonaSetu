// Voice (M6; build.md 6.4, 7.4 Voice Intent Agent, 8.1). Try a karigar's voice note in Hindi, Bengali,
// Kannada or English: record it or type it, see what was heard, which numbers code found, what the Lyzr
// agent understood, and the read-back reply. The karigar's own surface (WhatsApp simulator) arrives in M8;
// this screen is where the pipeline is tested and the M6 acceptance notes are recorded.
import { useGSAP } from "@gsap/react";
import { useMutation, useQuery } from "@tanstack/react-query";
import gsap from "gsap";
import { useLayoutEffect, useRef, useState } from "react";
import Magnet from "../../components/bits/Magnet";
import ShinyText from "../../components/bits/ShinyText";
import { Icon } from "../../components/Icon";
import { api, voice, type VoiceLang, type VoiceResult } from "../../lib/api";
import { useSession } from "../../lib/session";
import { VantaBg } from "../../motion/VantaFog";
import { Collect } from "./Collect";
import { LANG_NAME, Pipeline } from "./Pipeline";
import { MAX_SECONDS, useRecorder, Waveform } from "./Recorder";

const LANGS: { code: VoiceLang | null; label: string }[] = [
  { code: null, label: "Auto" }, { code: "hi", label: "हिन्दी" }, { code: "bn", label: "বাংলা" },
  { code: "kn", label: "ಕನ್ನಡ" }, { code: "en", label: "English" },
];
const OPEN = new Set(["draft", "issued", "in_progress", "returned"]);

function LangPicker({ lang, setLang }: { lang: VoiceLang | null; setLang: (l: VoiceLang | null) => void }) {
  const box = useRef<HTMLDivElement>(null);
  const pill = useRef<HTMLSpanElement>(null);
  useLayoutEffect(() => {
    const b = box.current?.querySelector<HTMLElement>(`[data-l="${lang ?? "auto"}"]`);
    if (b && pill.current) gsap.to(pill.current, { x: b.offsetLeft, width: b.offsetWidth, autoAlpha: 1, duration: 0.5, ease: "elastic.out(1, 0.8)" });
  }, [lang]);
  return (
    <div ref={box} role="radiogroup" aria-label="Language" className="relative flex max-w-full gap-1 overflow-x-auto rounded-full border border-white/15 bg-white/5 p-1">
      <span ref={pill} aria-hidden className="invisible absolute left-0 top-1 h-[calc(100%-0.5rem)] rounded-full bg-gold" />
      {LANGS.map((l) => (
        <button key={l.label} data-l={l.code ?? "auto"} role="radio" aria-checked={lang === l.code} onClick={() => setLang(l.code)}
          className={`relative z-10 !min-h-[40px] whitespace-nowrap rounded-full px-3.5 text-sm font-semibold transition-colors ${lang === l.code ? "text-ink" : "text-cream/75 hover:text-cream"}`}>
          {l.label}
        </button>
      ))}
    </div>
  );
}

export default function VoiceLab() {
  const session = useSession()!;
  const status = useQuery({ queryKey: ["voice-status"], queryFn: voice.status, refetchInterval: 60_000 });
  const orders = useQuery({ queryKey: ["orders", session.shopId], queryFn: () => api.orders(session.shopId) });
  const prompts = useQuery({ queryKey: ["voice-prompts"], queryFn: voice.prompts, staleTime: Infinity });
  const [lang, setLang] = useState<VoiceLang | null>(null);
  const [orderCode, setOrderCode] = useState("");
  const [text, setText] = useState("");
  const [pending, setPending] = useState<VoiceResult | null>(null);       // audio kept, waiting for a typed transcript
  const [result, setResult] = useState<VoiceResult | null>(null);
  const hero = useRef<HTMLDivElement>(null);

  const send = useMutation({
    mutationFn: (q: { audio?: Blob; transcript?: string }) =>
      voice.note({ shopId: session.shopId, audio: q.audio, transcript: q.transcript, lang, orderCode: orderCode || null }),
    onSuccess: (r) => {
      if (r.need_transcript) { setPending(r); return; }
      setPending(null);
      setResult(r);
      requestAnimationFrame(() => document.getElementById("voice-result")?.scrollIntoView({ behavior: "smooth", block: "start" }));
    },
  });
  const rec = useRecorder((blob) => send.mutate({ audio: blob }));
  const live = rec.state === "recording";
  const stt = status.data?.speech.stt;

  useGSAP(() => {
    gsap.to(".rec-ring", { scale: live ? 1.55 : 1, autoAlpha: live ? 0 : 0.5, duration: live ? 1.1 : 0.3, repeat: live ? -1 : 0, ease: "power1.out", stagger: 0.35 });
  }, { scope: hero, dependencies: [live] });

  const open = (orders.data ?? []).filter((o) => OPEN.has(o.status)).sort((a, b) => a.code.localeCompare(b.code));
  const examples = (prompts.data ?? []).filter((_, i) => [0, 2, 3, 7, 9, 14, 17, 19].includes(i));

  return (
    <div className="grid grid-cols-1 gap-6" data-testid="voice-lab">
      <header className="min-w-0">
        <p className="label">Voice · Lyzr Voice Intent Agent</p>
        <h1 className="text-4xl lg:text-5xl">Say it in any language</h1>
        <p className="mt-1 max-w-2xl text-muted">A karigar answers on WhatsApp by voice: “unnees point nau sau saat gram, sahi hai”. Code finds the numbers,
          the agent works out what they mean, and the reply reads it back in their language.</p>
      </header>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1.2fr_1fr]">
        <VantaBg kind="waves" className="rounded-[1.75rem] text-cream shadow-[0_30px_60px_-30px_rgba(28,24,18,0.8)]">
          <div ref={hero} className="flex h-full flex-col gap-5 p-6 lg:p-8">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <LangPicker lang={lang} setLang={setLang} />
              <span className={`chip ${stt ? "bg-ok/20 text-cream" : "bg-white/10 text-cream/80"}`} data-testid="speech-status">
                {stt ? `Speech-to-text: ${status.data?.speech.engine}` : "Speech-to-text off · type instead"}
              </span>
            </div>

            <div className="grid place-items-center gap-4 py-2">
              <Magnet padding={60} magnetStrength={4}>
                <button onClick={live ? rec.stop : rec.start} disabled={send.isPending || rec.state === "unsupported" || rec.state === "asking"}
                  aria-label={live ? "Stop and send" : "Record a voice note"} data-testid="record"
                  className={`relative grid size-28 place-items-center rounded-full text-ink shadow-[0_0_60px_-10px_rgba(217,164,65,0.9)] transition-colors ${live ? "bg-cream" : "bg-gold hover:bg-gold-soft"} disabled:opacity-50`}>
                  <span aria-hidden className="rec-ring absolute inset-0 rounded-full border-2 border-gold-soft opacity-50" />
                  <span aria-hidden className="rec-ring absolute inset-0 rounded-full border-2 border-gold-soft opacity-50" />
                  {live ? <span className="size-8 rounded-md bg-bad" /> : <Icon name="mic" className="size-10" />}
                </button>
              </Magnet>
              <Waveform active={live} sample={rec.sample} />
              <p className="min-h-6 text-center text-cream/85">
                {live ? <ShinyText text={`Listening… ${rec.seconds.toFixed(1)} s · tap to send (max ${MAX_SECONDS} s)`} color="#f1d9a6" shineColor="#ffffff" speed={2} />
                  : send.isPending ? <ShinyText text="Understanding…" color="#f1d9a6" shineColor="#ffffff" speed={1.6} />
                  : rec.state === "denied" ? "Microphone blocked: allow it in the browser, or type below."
                  : rec.state === "unsupported" ? "This browser cannot record; type below."
                  : "Tap to record a voice note"}
              </p>
            </div>

            <label className="flex flex-wrap items-center gap-2 text-sm text-cream/75">
              About order
              <select value={orderCode} onChange={(e) => setOrderCode(e.target.value)} data-testid="voice-order"
                className="!min-h-[40px] rounded-full border border-white/15 bg-ink/40 px-3 text-cream outline-none">
                <option value="">any open order</option>
                {open.map((o) => <option key={o.code} value={o.code}>{o.code} · {o.design ?? o.process}</option>)}
              </select>
            </label>
          </div>
        </VantaBg>

        <section className="card grid min-w-0 grid-cols-1 content-start gap-4 p-5 lg:p-6">
          <div>
            <h2 className="text-2xl">{pending ? "Type what was said" : "Or type the note"}</h2>
            <p className="text-sm text-muted">
              {pending ? <>Recording kept ({pending.seconds} s). {pending.reason}.</> : "Any script or English letters: হ্যাঁ, ঠিক আছে · haan sahi hai · ಸರಿ ಇದೆ"}
            </p>
          </div>
          {pending?.audio_url && <audio controls src={pending.audio_url} className="w-full" />}
          <form onSubmit={(e) => { e.preventDefault(); if (text.trim()) send.mutate({ transcript: text.trim() }); }} className="grid gap-3">
            <textarea value={text} onChange={(e) => setText(e.target.value)} rows={3} data-testid="voice-text"
              placeholder="unnees point nau sau saat gram mila, sahi hai"
              className="w-full rounded-2xl border border-line bg-white p-4 text-lg outline-none focus:border-gold-deep" />
            <button className="btn-ink h-12" disabled={!text.trim() || send.isPending} data-testid="voice-send">
              {send.isPending ? "Understanding…" : "Understand"}
            </button>
          </form>
          {send.isError && <p className="text-bad">{String((send.error as Error).message)}</p>}
          <div>
            <p className="label mb-2">Try one</p>
            <div className="flex min-w-0 flex-wrap gap-2">
              {examples.map((p) => (
                <button key={p.id} onClick={() => { setText(p.say); setLang(p.lang); }} lang={p.lang}
                  className="chip min-w-0 max-w-full bg-paper text-left text-sm hover:bg-line" title={p.situation}>
                  <span className="block min-w-0 truncate">{LANG_NAME[p.lang]} · {p.say}</span>
                </button>
              ))}
            </div>
          </div>
          {status.data && !status.data.agent.voice_intent && (
            <p className="rounded-xl bg-warn/10 p-3 text-sm text-warn">No Lyzr agent configured: answers come from the rule-based fallback. Run <code>python -m lyzr.provision voice_intent</code>.</p>
          )}
        </section>
      </div>

      <div id="voice-result" className="scroll-mt-24">
        {result?.intent ? <Pipeline r={result} canSpeak={!!status.data?.speech.tts} /> : (
          <p className="rounded-2xl border border-dashed border-line p-6 text-center text-muted">Record or type a note to see each step: heard → numbers → agent → reply.</p>
        )}
      </div>

      <Collect />
    </div>
  );
}
