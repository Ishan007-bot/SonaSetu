// Record the 20 evaluation notes (M6 acceptance: >= 18/20 right on hi, bn, kn voice notes).
// A volunteer reads each situation in their own words. Recordings are kept only with consent and land in
// data/collected/voice/ with their expected answer; `python -m ml.eval.eval_voice --audio` scores them.
import { useGSAP } from "@gsap/react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import gsap from "gsap";
import { useRef, useState } from "react";
import CountUp from "../../components/bits/CountUp";
import { Icon } from "../../components/Icon";
import { voice, type VoiceLang, type VoicePrompt } from "../../lib/api";
import { LANG_NAME } from "./Pipeline";
import { useRecorder, Waveform } from "./Recorder";

const LANGS: VoiceLang[] = ["hi", "bn", "kn"];

function PromptRow({ p, count, consent, onSaved }: { p: VoicePrompt; count: number; consent: boolean; onSaved: () => void }) {
  const [err, setErr] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const rec = useRecorder(async (blob) => {
    setSaving(true);
    setErr(null);
    try { await voice.sample(p.id, blob); onSaved(); } catch (e) { setErr(String((e as Error).message)); } finally { setSaving(false); }
  });
  const live = rec.state === "recording";
  return (
    <li className="prompt-row rounded-2xl border border-line bg-white/85 p-4" data-prompt={p.id}>
      <div className="flex items-start gap-3">
        <div className="min-w-0 flex-1">
          <p className="text-xs text-muted">{p.id} · {p.situation}</p>
          <p className="mt-1 text-lg leading-snug" lang={p.lang}>{p.say}</p>
          <p className="text-sm text-muted">{p.roman}</p>
        </div>
        <button disabled={!consent || saving || rec.state === "unsupported"} onClick={live ? rec.stop : rec.start}
          aria-label={live ? `Stop recording ${p.id}` : `Record ${p.id}`}
          className={`grid size-12 shrink-0 place-items-center rounded-full transition-colors disabled:opacity-40 ${live ? "bg-bad text-cream" : "bg-ink text-gold hover:bg-ink-soft"}`}>
          {live ? <span className="size-4 rounded-sm bg-cream" /> : <Icon name="mic" />}
        </button>
      </div>
      {live && <Waveform active sample={rec.sample} className="!h-10" />}
      <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
        {count > 0 ? <span className="chip bg-ok/15 text-ok"><Icon name="check" className="mr-1 size-3.5" />{count} recorded</span>
          : <span className="chip bg-line text-muted">not yet</span>}
        {live && <span className="num text-bad">{rec.seconds.toFixed(1)} s</span>}
        {saving && <span className="text-muted">Saving…</span>}
        {rec.state === "denied" && <span className="text-bad">Microphone blocked. Allow it in the browser.</span>}
        {err && <span className="text-bad">{err}</span>}
      </div>
    </li>
  );
}

export function Collect() {
  const qc = useQueryClient();
  const prompts = useQuery({ queryKey: ["voice-prompts"], queryFn: voice.prompts, staleTime: Infinity });
  const samples = useQuery({ queryKey: ["voice-samples"], queryFn: voice.samples });
  const [lang, setLang] = useState<VoiceLang>("hi");
  const [consent, setConsent] = useState(false);
  const box = useRef<HTMLElement>(null);
  const done = Object.keys(samples.data?.by_prompt ?? {}).length;

  useGSAP(() => {
    gsap.fromTo(".prompt-row", { autoAlpha: 0, x: -14 }, { autoAlpha: 1, x: 0, stagger: 0.06, duration: 0.45, ease: "power3.out" });
  }, { scope: box, dependencies: [lang, prompts.data?.length] });

  return (
    <section ref={box} className="card grid grid-cols-1 gap-4 p-5 lg:p-6" data-testid="voice-collect">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <p className="label">M6 acceptance set</p>
          <h2 className="text-3xl">Record the 20 test notes</h2>
          <p className="max-w-xl text-sm text-muted">Ask a Hindi, Bengali or Kannada speaker to say each line in their own words, as they would on WhatsApp.
            The system must get the intent and the weight right on at least 18 of 20.</p>
        </div>
        <div className="text-right">
          <p className="num font-display text-5xl"><CountUp to={done} duration={0.8} /><span className="text-2xl text-muted">/20</span></p>
          <p className="text-xs text-muted">prompts recorded · {samples.data?.total ?? 0} notes</p>
        </div>
      </div>
      <label className="flex items-start gap-3 rounded-2xl bg-paper p-4 text-sm">
        <input type="checkbox" className="mt-1 size-5 accent-[#a8761f]" checked={consent} onChange={(e) => setConsent(e.target.checked)} data-testid="voice-consent" />
        <span>The speaker agrees that these recordings are kept on this project's server to test SonaSetu, and nowhere else. They can ask for them to be deleted.</span>
      </label>
      <div role="tablist" className="flex flex-wrap gap-2">
        {LANGS.map((l) => {
          const n = (prompts.data ?? []).filter((p) => p.lang === l);
          const got = n.filter((p) => samples.data?.by_prompt[p.id]).length;
          return (
            <button key={l} role="tab" aria-selected={lang === l} onClick={() => setLang(l)}
              className={`chip !min-h-[40px] px-4 text-sm font-semibold ${lang === l ? "bg-ink text-gold" : "bg-line text-muted hover:text-ink"}`}>
              {LANG_NAME[l]} <span className="ml-1 opacity-60">{got}/{n.length}</span>
            </button>
          );
        })}
      </div>
      <ul className="grid grid-cols-1 gap-3 lg:grid-cols-2">
        {(prompts.data ?? []).filter((p) => p.lang === lang).map((p) => (
          <PromptRow key={p.id} p={p} count={samples.data?.by_prompt[p.id] ?? 0} consent={consent}
            onSaved={() => qc.invalidateQueries({ queryKey: ["voice-samples"] })} />
        ))}
      </ul>
      <p className="text-xs text-muted">Then run <code className="rounded bg-paper px-1">docker compose exec api python -m ml.eval.eval_voice --audio</code> (needs the Sarvam key).</p>
    </section>
  );
}
