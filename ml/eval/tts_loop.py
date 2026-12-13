"""Rough check, NOT the M6 acceptance: Sarvam speaks each prompt, Sarvam hears it back, then the normal pipeline.
Shows whether the speech-to-text step loses weights or words. A machine voice is far cleaner than a karigar
on a phone, so expect real recordings to score lower.

    docker compose exec api python -m ml.eval.tts_loop
"""
import json
import time

from app.agents import voice_intent as vi
from app.db import SessionLocal
from app.ml import speech
from ml.eval.eval_voice import EVAL_SHOP, PROMPTS, score


def main() -> None:
    eng = speech.get_speech()
    prompts = json.loads(PROMPTS.read_text(encoding="utf-8"))
    ok_n, stt_ms = 0, []
    with SessionLocal() as session:
        for p in prompts:
            wav = eng.speak(p["say"], p["lang"])
            wav, _ = speech.to_wav16k(wav)
            t0 = time.perf_counter()
            stt = eng.transcribe(wav, None)                       # no language hint, like a real note
            stt_ms.append(int((time.perf_counter() - t0) * 1000))
            out = vi.understand(session, transcript=stt["text"], shop_id=EVAL_SHOP, lang=None, orders=p["orders"],
                                trigger="eval", stt=stt)
            ok, why = score(p["expected"], out["intent"])
            ok_n += ok
            print(f"{'OK  ' if ok else 'MISS'} {p['id']:6} {p['lang']} heard={stt['text'][:55]!r} lang={stt.get('lang')} "
                  f"-> {out['intent']['intent']} {out['intent'].get('weight_g')} {why}")
    stt_ms.sort()
    print(f"\n{ok_n}/{len(prompts)} correct through Sarvam TTS -> STT -> agent; "
          f"STT p95 {stt_ms[int(0.95 * (len(stt_ms) - 1))]} ms")


if __name__ == "__main__":
    main()
