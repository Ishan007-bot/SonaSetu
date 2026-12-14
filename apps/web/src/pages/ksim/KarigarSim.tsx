// Karigar simulator (/k-sim; build.md 9.1, 12; M8). A phone-frame chat in SonaSetu's own styling (not WhatsApp's)
// that goes through the same backend path real WhatsApp will: inbound note -> voice.received -> Voice Intent
// Agent -> confirmation in the ledger -> a spoken receipt in the karigar's language.
// Motion (build.md 8.1): React Bits AnimatedList for the chat bubbles, the GSAP microphone waveform while
// recording, a GSAP rail that draws the last exchange step by step, Vanta fog behind the phone on a laptop.
import { useGSAP } from "@gsap/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import gsap from "gsap";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import AnimatedList from "../../components/bits/AnimatedList";
import ShinyText from "../../components/bits/ShinyText";
import { Icon } from "../../components/Icon";
import { api, control, ksim, type SimMessage, type SimResult, type SimThread } from "../../lib/api";
import { useSession } from "../../lib/session";
import { VantaBg } from "../../motion/VantaFog";
import { MODE_STYLE } from "../control/Trace";
import { useRecorder, Waveform } from "../voice/Recorder";
import { deviceCanHear, deviceListen, speakMessage } from "./speech";

const LANG: Record<string, string> = { hi: "हिन्दी", bn: "বাংলা", kn: "ಕನ್ನಡ", ta: "தமிழ்", en: "English" };
const LANG_EN: Record<string, string> = { hi: "Hindi", bn: "Bengali", kn: "Kannada", ta: "Tamil", en: "English" };
const HEARD: Record<string, string> = { sarvam: "heard by Sarvam", device: "heard by this phone", typed: "typed", indic: "heard by IndicConformer" };
const INTENT: Record<string, string> = {
  confirm_weight: "Confirms the weight", dispute_weight: "Says the weight is different", report_delay: "Reports a delay",
  report_progress: "Reports progress", ask_payment: "Asks about payment", approve_settlement: "Approves the accounts",
  reject_settlement: "Rejects the accounts", declare_offplatform_work: "Other work", other: "Not clear",
};
const LIVE_TOPICS = ["message.queued", "message.delivered", "confirmation.recorded", "voice.received"];

const time = (iso: string | null) =>
  iso ? new Date(iso).toLocaleTimeString("en-IN", { hour: "2-digit", minute: "2-digit" }) : "";
const initials = (n: string | null) => (n ?? "K").split(/\s+/).map((w) => w[0]).slice(0, 2).join("").toUpperCase();

/* ---------------------------------------------------------------- data */
function useShopId() {
  const [params] = useSearchParams();
  const session = useSession();
  const shops = useQuery({ queryKey: ["shops"], queryFn: api.shops, enabled: !params.get("shop") && !session });
  return params.get("shop") ?? session?.shopId ?? shops.data?.find((s) => !s.name.startsWith("Test"))?.id ?? shops.data?.[0]?.id ?? null;
}

/** New messages arrive over the Control Room stream (the Order Agent's notice, our replies): re-read the thread. */
function useLiveThread(shopId: string | null, karigarId: string | null) {
  const qc = useQueryClient();
  const [live, setLive] = useState(false);
  useEffect(() => {
    if (!shopId || typeof EventSource === "undefined") return;
    const es = new EventSource(control.streamUrl(shopId));
    es.addEventListener("hello", () => setLive(true));
    es.onerror = () => setLive(false);
    const on = (m: MessageEvent) => {
      let e: { karigar_id?: string } = {};
      try { e = JSON.parse(m.data); } catch { /* keep {} */ }
      if (!e.karigar_id || e.karigar_id === karigarId) void qc.invalidateQueries({ queryKey: ["ksim-thread", karigarId] });
      void qc.invalidateQueries({ queryKey: ["ksim-karigars", shopId] });
    };
    LIVE_TOPICS.forEach((t) => es.addEventListener(t, on as EventListener));
    return () => { LIVE_TOPICS.forEach((t) => es.removeEventListener(t, on as EventListener)); es.close(); };
  }, [shopId, karigarId, qc]);
  return live;
}

/* ---------------------------------------------------------------- bubbles */
function Bars({ playing, n = 22, seed = 3 }: { playing: boolean; n?: number; seed?: number }) {
  const box = useRef<HTMLSpanElement>(null);
  useGSAP(() => {
    const bars = gsap.utils.toArray<HTMLElement>(".pb");
    if (!playing) { gsap.to(bars, { scaleY: (i) => 0.25 + 0.6 * Math.abs(Math.sin((i + seed) * 1.7)), duration: 0.3 }); return; }
    const t = gsap.to(bars, { scaleY: () => 0.2 + Math.random() * 0.8, duration: 0.18, ease: "sine.inOut",
      repeat: -1, repeatRefresh: true, stagger: { each: 0.02, from: "start" } });
    return () => t.kill();
  }, { scope: box, dependencies: [playing] });
  return (
    <span ref={box} aria-hidden className="flex h-7 flex-1 items-center gap-[3px]">
      {Array.from({ length: n }, (_, i) => (
        <span key={i} className="pb h-full w-[3px] origin-center rounded-full bg-current opacity-70"
          style={{ transform: `scaleY(${0.25 + 0.6 * Math.abs(Math.sin((i + seed) * 1.7))})` }} />
      ))}
    </span>
  );
}

function Bubble({ m, playing, onPlay, receipt }: {
  m: SimMessage; playing: boolean; onPlay: (m: SimMessage) => void; receipt?: SimResult["confirmation"];
}) {
  const [showText, setShowText] = useState(false);
  const mine = m.direction === "in";
  const sealed = m.template === "confirm_receipt" || m.template === "dispute_logged" || m.template === "already_confirmed";
  return (
    <div className={`flex w-full ${mine ? "justify-end" : "justify-start"}`} data-testid={`bubble-${m.direction}`}
      data-template={m.template ?? ""} data-playing={playing ? "1" : undefined}>
      <div className={`relative max-w-[84%] rounded-[1.15rem] px-3.5 py-2.5 text-[15px] leading-snug shadow-sm ${mine
        ? "rounded-br-md bg-gradient-to-br from-gold-soft to-[#ecc77c] text-ink"
        : "rounded-bl-md border border-line bg-white text-ink"}`}>
        {!mine && m.order_code && (
          <span className="mb-1 inline-flex items-center gap-1 font-mono text-[11px] font-semibold tracking-wide text-gold-deep">
            <Icon name="link" className="size-3" />{m.order_code}
          </span>
        )}
        {mine && m.has_audio ? (
          <div className="min-w-[13rem]">
            <div className="flex items-center gap-2">
              <button type="button" onClick={(e) => { e.stopPropagation(); onPlay(m); }} aria-label="Play voice note"
                className="grid size-9 shrink-0 place-items-center rounded-full bg-ink text-gold-soft">
                {playing ? <span className="size-3 rounded-[2px] bg-current" /> : <span className="ml-0.5 size-0 border-y-[6px] border-l-[10px] border-y-transparent border-l-current" />}
              </button>
              <Bars playing={playing} seed={m.id.charCodeAt(0)} />
            </div>
            <button type="button" onClick={(e) => { e.stopPropagation(); setShowText((v) => !v); }}
              className="mt-1.5 text-xs font-semibold text-ink/70 underline decoration-dotted underline-offset-2" data-testid="toggle-transcript">
              {showText ? "Hide text" : "Show what was heard"}
            </button>
            {showText && <p className="mt-1 text-[15px]" lang={m.language ?? undefined}>{m.transcript || "(nothing heard)"}</p>}
          </div>
        ) : (
          <p lang={m.language ?? undefined} className="whitespace-pre-line">{mine ? (m.transcript || m.text) : m.text}</p>
        )}
        {!mine && m.voice && (
          <button type="button" onClick={(e) => { e.stopPropagation(); onPlay(m); }} data-testid="play-reply"
            className={`mt-2 flex w-full items-center gap-2 rounded-full px-2 py-1 text-xs font-semibold ${playing ? "bg-gold/25 text-gold-deep" : "bg-paper text-muted hover:bg-gold/15"}`}>
            <Icon name="mic" className="size-3.5" />
            <span>{playing ? "Speaking…" : "Listen"}</span>
            <Bars playing={playing} n={14} seed={m.id.charCodeAt(1)} />
          </button>
        )}
        {sealed && (
          <span className={`mt-2 flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs font-semibold ${m.template === "dispute_logged" ? "bg-warn/12 text-warn" : "bg-ok/12 text-ok"}`}
            data-testid="sealed">
            <Icon name={m.template === "dispute_logged" ? "alert" : "shield"} className="size-3.5" />
            {m.template === "dispute_logged" ? "Your weight is recorded; the jeweller is told" : "Confirmed in the ledger"}
            {receipt && <span className="ml-auto font-mono">#{receipt.entry_seq}</span>}
          </span>
        )}
        {m.awaits && (
          <span className="mt-2 block rounded-lg bg-gold/15 px-2 py-1 text-xs font-semibold text-gold-deep" data-testid="awaits">
            Waiting for your answer
          </span>
        )}
        <span className={`mt-1 flex items-center justify-end gap-1 text-[11px] ${mine ? "text-ink/55" : "text-muted"}`}>
          {mine && m.heard_by && <span>{HEARD[m.heard_by] ?? m.heard_by} ·</span>}
          {time(m.created_at)}
          {!mine && (m.delivered_at ? <span className="text-gold-deep" aria-label="delivered">✓✓</span> : <span aria-label="sent">✓</span>)}
        </span>
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- composer */
type Pending = { blob: Blob; seconds: number; lang: string };

function Composer({ lang, setLang, langs, busy, onText, onVoice }: {
  lang: string; setLang: (l: string) => void; langs: string[]; busy: boolean;
  onText: (t: string) => void; onVoice: (blob: Blob, secs: number, heard: string) => void;
}) {
  const [text, setText] = useState("");
  const listener = useRef<ReturnType<typeof deviceListen> | null>(null);
  const cancelled = useRef(false);
  const rec = useRecorder(async (blob, secs) => {
    const heard = (await listener.current?.stop()) ?? "";
    listener.current = null;
    if (!cancelled.current) onVoice(blob, secs, heard);
  });
  const recording = rec.state === "recording";
  const begin = () => {
    if (busy || rec.state !== "idle") return;
    cancelled.current = false;
    listener.current = deviceListen(lang);
    void rec.start();
  };
  const end = () => { if (recording) rec.stop(); };
  const cancel = () => { cancelled.current = true; rec.stop(); };

  return (
    <div className="border-t border-line bg-cream/95 px-3 pb-3 pt-2 backdrop-blur">
      {recording ? (
        <div className="flex items-center gap-2" data-testid="recording">
          <button type="button" onClick={cancel} className="grid size-11 place-items-center rounded-full text-bad hover:bg-bad/10" aria-label="Cancel">
            <Icon name="trash" />
          </button>
          <div className="flex flex-1 items-center gap-2 rounded-full bg-ink px-3">
            <span className="size-2.5 animate-pulse rounded-full bg-bad" />
            <span className="w-10 font-mono text-sm text-cream tabular-nums">{rec.seconds.toFixed(1)}</span>
            <Waveform active sample={rec.sample} className="!h-10 flex-1 overflow-hidden" />
          </div>
          <button type="button" onPointerUp={end} onClick={end} aria-label="Send voice note"
            className="grid size-12 place-items-center rounded-full bg-gold text-ink shadow-lg">
            <Icon name="arrow" />
          </button>
        </div>
      ) : (
        <form className="flex items-end gap-2" onSubmit={(e) => { e.preventDefault(); if (text.trim() && !busy) { onText(text.trim()); setText(""); } }}>
          <select value={lang} onChange={(e) => setLang(e.target.value)} aria-label="Language"
            className="h-11 rounded-full border border-line bg-white px-2 text-sm font-semibold text-ink" data-testid="sim-lang">
            {langs.map((l) => <option key={l} value={l}>{LANG[l] ?? l}</option>)}
          </select>
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder="Type a message"
            className="h-11 min-w-0 flex-1 rounded-full border border-line bg-white px-4 text-[15px] outline-none focus:border-gold"
            data-testid="sim-text" lang={lang} />
          {text.trim() ? (
            <button className="grid size-11 shrink-0 place-items-center rounded-full bg-gold text-ink" disabled={busy} aria-label="Send" data-testid="sim-send">
              <Icon name="arrow" />
            </button>
          ) : (
            <button type="button" disabled={busy || rec.state === "unsupported" || rec.state === "denied"}
              onPointerDown={(e) => { e.preventDefault(); begin(); }} onPointerUp={end} onPointerLeave={end}
              onKeyDown={(e) => { if ((e.key === " " || e.key === "Enter") && !e.repeat) { e.preventDefault(); recording ? end() : begin(); } }}
              aria-label="Hold to record a voice note" data-testid="sim-mic"
              className="relative grid size-11 shrink-0 touch-none select-none place-items-center rounded-full bg-ink text-gold-soft disabled:opacity-40">
              {busy ? <span className="size-4 animate-spin rounded-full border-2 border-gold-soft border-t-transparent" /> : <Icon name="mic" />}
            </button>
          )}
        </form>
      )}
      <p className="mt-1.5 px-1 text-[11px] text-muted">
        {rec.state === "denied" ? "Microphone blocked: allow it in the browser, or type." :
          rec.state === "unsupported" ? "This browser cannot record: type instead." :
            recording ? "Release to send · bin to cancel" : "Hold the mic to speak, or type"}
      </p>
    </div>
  );
}

/* ---------------------------------------------------------------- what just happened (laptop side panel) */
function Exchange({ r, spoken }: { r: SimResult | null; spoken: string | null }) {
  const box = useRef<HTMLDivElement>(null);
  useGSAP(() => {
    if (!r) return;
    gsap.fromTo(".xrail", { scaleY: 0 }, { scaleY: 1, duration: 1.1, ease: "power2.inOut", transformOrigin: "top" });
    gsap.fromTo(".xstep", { autoAlpha: 0, x: -14 }, { autoAlpha: 1, x: 0, stagger: 0.22, duration: 0.45, ease: "power3.out" });
  }, { scope: box, dependencies: [r?.inbound?.id] });
  if (!r?.inbound) {
    return (
      <div className="rounded-[1.25rem] border border-white/10 bg-white/5 p-5 text-cream/70">
        <p className="label !text-cream/50">What happens</p>
        <ol className="mt-3 grid gap-2 text-[15px]">
          <li>1. Gold is issued at the shop. The Order Agent sends the karigar a notice here.</li>
          <li>2. The karigar answers with a voice note, in their own language.</li>
          <li>3. The Voice Intent Agent reads it. A "yes" confirms the ledger entry.</li>
          <li>4. A spoken receipt goes back, in the same language.</li>
        </ol>
      </div>
    );
  }
  const it = r.intent;
  const steps = [
    { k: "Heard", v: r.inbound.transcript || r.inbound.text, sub: HEARD[r.inbound.heard_by ?? "typed"] ?? r.inbound.heard_by, lang: r.inbound.language },
    { k: "Understood", v: it ? INTENT[it.intent] ?? it.intent : "-", sub: it ? `${it.order_code ?? "no order"}${it.weight_g != null ? ` · ${it.weight_g.toFixed(3)} g` : ""} · confidence ${Math.round((it.confidence ?? 0) * 100)}%` : "", mode: r.mode },
    { k: "Ledger", v: r.confirmation ? (r.confirmation.status === "confirmed" ? `Entry #${r.confirmation.entry_seq} confirmed by the karigar` : `Entry #${r.confirmation.entry_seq}: karigar's weight recorded as a dispute`) : "No change to the ledger",
      sub: r.confirmation ? `Order ${r.confirmation.order_code}` : (r.reply?.awaits ? "We read the weight back and wait for a yes" : "Acknowledged"), ok: !!r.confirmation },
    { k: "Spoken reply", v: r.reply?.text ?? "", sub: spoken ?? "", lang: r.reply?.language },
  ];
  return (
    <div ref={box} className="relative rounded-[1.25rem] border border-white/10 bg-white/5 p-5" data-testid="exchange">
      <p className="label !text-cream/50">Last note, step by step</p>
      <div className="relative mt-4 pl-6">
        <span className="xrail absolute left-[7px] top-1 bottom-1 w-[2px] rounded bg-gradient-to-b from-gold via-gold/60 to-gold/10" />
        {steps.map((s) => (
          <div key={s.k} className="xstep relative mb-4 last:mb-0">
            <span className={`absolute -left-[23px] top-1 size-3.5 rounded-full ring-4 ring-ink ${s.ok ? "bg-ok" : "bg-gold"}`} />
            <p className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-gold-soft/80">
              {s.k}{s.mode && <span className={`chip !py-0 text-[10px] normal-case ${MODE_STYLE[s.mode]}`}>{s.mode === "live" ? "Lyzr live" : s.mode}</span>}
            </p>
            <p className="mt-0.5 text-[15px] leading-snug text-cream" lang={s.lang ?? undefined}>{s.v}</p>
            {s.sub && <p className="text-xs text-cream/55">{s.sub}</p>}
          </div>
        ))}
      </div>
    </div>
  );
}

/* ---------------------------------------------------------------- page */
export default function KarigarSim() {
  const shopId = useShopId();
  const [params, setParams] = useSearchParams();
  const qc = useQueryClient();
  const karigars = useQuery({ queryKey: ["ksim-karigars", shopId], queryFn: () => ksim.karigars(shopId!), enabled: !!shopId });
  const samples = useQuery({ queryKey: ["ksim-samples"], queryFn: ksim.samples, staleTime: Infinity });
  const kid = params.get("k") ?? karigars.data?.find((k) => k.waiting)?.id ?? karigars.data?.[0]?.id ?? null;
  const thread = useQuery({ queryKey: ["ksim-thread", kid], queryFn: () => ksim.thread(kid!), enabled: !!kid, refetchInterval: 20_000 });
  const live = useLiveThread(shopId, kid);
  const t: SimThread | undefined = thread.data;

  const langs = useMemo(() => {
    const ls = [...new Set([t?.karigar.language, ...(t?.karigar.languages ?? []), "hi", "bn", "kn"].filter(Boolean) as string[])];
    return ls;
  }, [t]);
  const [lang, setLang] = useState<string>("bn");
  useEffect(() => { if (t?.karigar.language) setLang(t.karigar.language); }, [t?.karigar.id, t?.karigar.language]);

  const [last, setLast] = useState<SimResult | null>(null);
  const [receipts, setReceipts] = useState<Record<string, SimResult["confirmation"]>>({});
  const [playing, setPlaying] = useState<string | null>(null);
  const [spoken, setSpoken] = useState<string | null>(null);
  const [autoplay, setAutoplay] = useState(true);
  const [pending, setPending] = useState<Pending | null>(null);
  const [typed, setTyped] = useState("");
  const stopRef = useRef<() => void>(() => {});
  const audioRef = useRef<HTMLAudioElement | null>(null);

  const play = useCallback(async (m: SimMessage) => {
    stopRef.current();
    audioRef.current?.pause();
    if (playing === m.id) { setPlaying(null); return; }
    setPlaying(m.id);
    if (m.direction === "in") {                     // the karigar's own note, as recorded
      const a = new Audio(ksim.audioUrl(m.id));
      audioRef.current = a;
      a.onended = a.onerror = () => setPlaying((p) => (p === m.id ? null : p));
      try { await a.play(); } catch { setPlaying(null); }
      return;
    }
    const s = await speakMessage(m.id, m.text, m.language ?? lang);
    stopRef.current = s.stop;
    setSpoken(s.engine === "server" ? "spoken by Sarvam" : s.engine === "device" ? "spoken by this phone's voice (no Sarvam key)" : "no voice on this device");
    await s.done;
    setPlaying((p) => (p === m.id ? null : p));
  }, [playing, lang]);

  const after = useCallback((r: SimResult) => {
    if (r.need_transcript) return;
    setLast(r);
    if (r.reply && r.confirmation) setReceipts((x) => ({ ...x, [r.reply!.id]: r.confirmation }));
    qc.setQueryData<SimThread>(["ksim-thread", kid], (old) => old && r.inbound && r.reply ? {
      ...old, waiting: r.reply.awaits ? { await: r.reply.awaits, order_code: r.reply.order_code } : null,
      messages: [...old.messages.filter((m) => m.id !== r.inbound!.id && m.id !== r.reply!.id), r.inbound, r.reply],
    } : old);
    void qc.invalidateQueries({ queryKey: ["ksim-karigars", shopId] });
    if (autoplay && r.reply?.voice) void play(r.reply);
  }, [qc, kid, shopId, autoplay, play]);

  const send = useMutation({
    mutationFn: (q: { text?: string; audio?: Blob; deviceTranscript?: string; lang: string }) => ksim.send(kid!, q),
    onSuccess: (r, q) => {
      if (r.need_transcript && q.audio) { setPending({ blob: q.audio, seconds: r.seconds ?? 0, lang: q.lang }); return; }
      setPending(null);
      after(r);
    },
  });

  // the chat: newest at the bottom, scrolled into view as bubbles pop in
  const chat = useRef<HTMLDivElement>(null);
  const [chatH, setChatH] = useState(420);
  useEffect(() => {
    const el = chat.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setChatH(Math.max(200, el.clientHeight)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  const msgs = t?.messages ?? [];
  useEffect(() => {
    const vp = chat.current?.querySelector<HTMLElement>("[role=listbox]");
    if (vp) requestAnimationFrame(() => vp.scrollTo({ top: vp.scrollHeight, behavior: "smooth" }));
  }, [msgs.length, chatH, pending]);

  const page = useRef<HTMLDivElement>(null);
  useGSAP(() => {
    gsap.from(".sim-phone", { y: 40, autoAlpha: 0, duration: 0.9, ease: "power3.out" });
    gsap.from(".sim-side > *", { y: 24, autoAlpha: 0, stagger: 0.12, duration: 0.7, ease: "power3.out", delay: 0.2 });
  }, { scope: page });

  const who = t?.karigar;
  const waiting = t?.waiting;
  const speechNote = t ? (t.speech.stt ? "Voice notes are heard by Sarvam." :
    deviceCanHear() ? "No Sarvam key: this phone's recogniser hears the voice note (Chrome sends audio to Google)." :
      "No Sarvam key and no recogniser in this browser: you will be asked to type what you said.") : "";

  return (
    <div ref={page} className="relative min-h-dvh overflow-x-hidden bg-ink text-cream">
      <VantaBg kind="fog" className="pointer-events-none !fixed inset-0 hidden opacity-60 md:block" />
      <div className="relative mx-auto flex min-h-dvh max-w-6xl flex-col items-stretch gap-8 md:flex-row md:items-center md:justify-center md:px-6 md:py-8">

        {/* side panel: laptop only */}
        <aside className="sim-side hidden w-[22rem] shrink-0 flex-col gap-4 md:flex">
          <div className="flex items-center justify-between">
            <Link to="/control" className="flex items-center gap-2 text-sm text-cream/60 hover:text-gold"><Icon name="back" className="size-4" />Control Room</Link>
            {kid && <Link to={`/passport/${kid}`} className="flex items-center gap-1.5 text-sm text-gold hover:underline" data-testid="open-passport"><Icon name="shield" className="size-4" />Work Passport</Link>}
          </div>
          <div>
            <p className="label !text-gold-soft/70">Karigar phone · simulator</p>
            <h1 className="mt-1 font-display text-4xl leading-tight">No app. <ShinyText text="Just a voice note." speed={3} className="text-gold" /></h1>
            <p className="mt-2 text-cream/65">The karigar answers in Bengali, Hindi or Kannada. The same path real WhatsApp uses: note → agent → ledger → spoken receipt.</p>
          </div>
          {(karigars.data?.length ?? 0) > 1 && (
            <div className="flex flex-wrap gap-2" data-testid="karigar-picker">
              {karigars.data!.map((k) => (
                <button key={k.id} onClick={() => { setParams((p) => { p.set("k", k.id); return p; }); setLast(null); }}
                  className={`chip relative ${k.id === kid ? "bg-gold text-ink" : "bg-white/10 text-cream hover:bg-white/20"}`}>
                  {k.name ?? "Karigar"}
                  {k.waiting && <span className="absolute -right-0.5 -top-0.5 size-2.5 rounded-full bg-bad ring-2 ring-ink" />}
                </button>
              ))}
            </div>
          )}
          <Exchange r={last} spoken={spoken} />
          <p className="text-xs text-cream/45">{speechNote}</p>
        </aside>

        {/* the phone */}
        <section className="sim-phone relative mx-auto flex h-dvh w-full flex-col overflow-hidden bg-cream text-ink md:h-[min(52rem,calc(100dvh-4rem))] md:w-[25rem] md:rounded-[2.8rem] md:border-[10px] md:border-[#0e0c09] md:shadow-[0_40px_90px_-20px_rgba(0,0,0,0.8),0_0_0_1px_rgba(217,164,65,0.25)]"
          data-testid="sim-phone">
          <span className="pointer-events-none absolute left-1/2 top-1.5 z-20 hidden h-6 w-28 -translate-x-1/2 rounded-full bg-[#0e0c09] md:block" />
          {/* header */}
          <header className="relative z-10 flex items-center gap-3 bg-ink px-3 pb-3 pt-3 text-cream md:pt-9">
            <Link to="/control" className="grid size-9 place-items-center rounded-full hover:bg-white/10 md:hidden" aria-label="Back"><Icon name="back" className="size-5" /></Link>
            <span className="grid size-10 place-items-center rounded-full bg-gradient-to-br from-gold to-gold-deep font-display text-lg text-ink">S</span>
            <div className="min-w-0 flex-1">
              <p className="truncate font-semibold leading-tight">SonaSetu</p>
              <p className="truncate text-xs text-cream/60">
                {live ? <span className="text-[#9be3b6]">online</span> : "connecting…"} · to {who?.name ?? "karigar"} · {LANG_EN[who?.language ?? ""] ?? ""}
              </p>
            </div>
            {(karigars.data?.length ?? 0) > 1 && (
              <select value={kid ?? ""} onChange={(e) => { setParams((p) => { p.set("k", e.target.value); return p; }); setLast(null); }}
                className="max-w-[7.5rem] rounded-full bg-white/10 px-2 py-1 text-xs text-cream md:hidden" aria-label="Karigar">
                {karigars.data!.map((k) => <option key={k.id} value={k.id} className="text-ink">{k.name}</option>)}
              </select>
            )}
            <button type="button" onClick={() => setAutoplay((v) => !v)} aria-pressed={autoplay}
              title="Play replies aloud" className={`grid size-9 place-items-center rounded-full ${autoplay ? "text-gold" : "text-cream/40"} hover:bg-white/10`}>
              <Icon name={autoplay ? "mic" : "motion-off"} className="size-5" />
            </button>
          </header>

          {waiting && (
            <div className="z-10 flex items-center gap-2 border-b border-gold/30 bg-gold/15 px-3 py-1.5 text-xs font-semibold text-gold-deep" data-testid="waiting-banner">
              <span className="relative flex size-2"><span className="absolute size-full animate-ping rounded-full bg-gold opacity-70" /><span className="relative size-2 rounded-full bg-gold" /></span>
              {waiting.await === "confirm_entry" ? `${waiting.order_code}: is the weight right? Say "yes"` : `${waiting.order_code}: is your weight right? Say "yes" or "no"`}
            </div>
          )}

          {/* chat */}
          <div ref={chat} className="relative min-h-0 flex-1 bg-[radial-gradient(circle_at_20%_10%,rgba(217,164,65,0.10),transparent_45%),radial-gradient(circle_at_90%_80%,rgba(217,164,65,0.08),transparent_40%)] bg-paper px-1">
            {thread.isLoading || !kid ? (
              <p className="p-6 text-center text-sm text-muted">{karigars.data && !karigars.data.length ? "No karigars with orders in this shop yet." : "Loading…"}</p>
            ) : msgs.length === 0 ? (
              <div className="grid h-full place-items-center p-6 text-center text-sm text-muted">
                <p>No messages yet. Issue gold to {who?.name ?? "this karigar"} from the shop or the Control Room; the notice arrives here.</p>
              </div>
            ) : (
              <AnimatedList
                key={kid}
                items={msgs.map((m) => ({ id: m.id, title: m.text }))}
                renderItem={(_it, i) => <Bubble m={msgs[i]} playing={playing === msgs[i].id} onPlay={play} receipt={receipts[msgs[i].id]} />}
                initialSelectedIndex={-1}
                selectOnHover={false}
                enableArrowNavigation={false}
                animation="pop"
                animateOnce
                frame={false}
                theme="light"
                showGradients
                fadeSize={28}
                gap={8}
                width="100%"
                maxHeight={chatH}
                className="!w-full"
                itemClassName="![background:transparent] ![box-shadow:none] !cursor-default !p-0 !px-2 ![filter:none] [&>[aria-hidden]]:hidden"
                style={{ "--al-ring": "transparent", "--al-ring-fill": "transparent" } as React.CSSProperties}
              />
            )}
          </div>

          {pending && (
            <form className="border-t border-warn/30 bg-warn/10 px-3 py-2" data-testid="need-transcript"
              onSubmit={(e) => { e.preventDefault(); if (typed.trim()) { send.mutate({ audio: pending.blob, deviceTranscript: typed.trim(), lang: pending.lang }); setTyped(""); } }}>
              <p className="text-xs font-semibold text-warn">The note was saved but nothing could hear it here. Type what was said:</p>
              <div className="mt-1 flex gap-2">
                <input value={typed} onChange={(e) => setTyped(e.target.value)} lang={pending.lang} autoFocus
                  className="h-10 min-w-0 flex-1 rounded-full border border-line bg-white px-3 text-sm outline-none focus:border-gold" />
                <button className="btn-gold h-10 px-4 text-sm">Send</button>
                <button type="button" className="text-xs text-muted" onClick={() => setPending(null)}>Discard</button>
              </div>
            </form>
          )}

          {/* ready notes (build.md 12: for a noisy room) */}
          <div className="flex gap-1.5 overflow-x-auto border-t border-line bg-cream px-3 pt-2 [scrollbar-width:none]" data-testid="samples">
            {(samples.data ?? []).map((s) => (
              <button key={s.id} type="button" disabled={send.isPending || !kid} title={s.say} data-testid={`sample-${s.id}`}
                onClick={() => send.mutate({ text: s.text, lang: s.lang })}
                className="shrink-0 rounded-full border border-gold/40 bg-white px-3 py-1 text-[13px] text-ink hover:border-gold hover:bg-gold/10 disabled:opacity-50" lang={s.lang}>
                <span className="mr-1 text-[10px] font-bold uppercase text-gold-deep">{s.lang}</span>{s.text}
              </button>
            ))}
          </div>
          {send.isError && <p className="bg-bad/10 px-3 py-1 text-xs text-bad">{(send.error as Error).message}</p>}
          <Composer lang={lang} setLang={setLang} langs={langs} busy={send.isPending}
            onText={(text) => send.mutate({ text, lang })}
            onVoice={(blob, _s, heard) => send.mutate({ audio: blob, deviceTranscript: heard || undefined, lang })} />
        </section>

      </div>
      <span className="sr-only" aria-live="polite">{playing ? "Playing reply" : ""}</span>
    </div>
  );
}
