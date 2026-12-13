"""Voice-note metrics -> ml/eval/results.json (build.md 11, M6 acceptance).

    docker compose exec api python -m ml.eval.eval_voice --audio        # recorded notes (the M6 acceptance)
    docker compose exec api python -m ml.eval.eval_voice --text         # the 20 prompts as typed text
    docker compose exec api python -m ml.eval.eval_voice --text --roman # the same, romanised
    add --fallback to measure the rule-based path alone (no Lyzr)

Audio set: data/collected/voice/labels.csv + WAVs, recorded with consent on /lab/voice (or dropped in by hand
with the same columns). Each note: speech-to-text -> number normaliser -> Voice Intent Agent -> guard.

A note counts as correct when the intent matches and, where the prompt has a weight or a day count, that
matches too (weight to the milligram). M6 passes at >= 18 of 20 on the audio set.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from app.agents import voice_intent as vi
from app.config import settings
from app.db import SessionLocal
from app.ml import speech

RESULTS = "ml/eval/results.json"
PROMPTS = Path("data/synth/voice_prompts.json")
AUDIO_DIR = Path("data/collected/voice")
EVAL_SHOP = uuid.UUID("00000000-0000-4000-8000-00000000e7a1")    # only used as the Lyzr user id


def score(expected: dict, got: dict) -> tuple[bool, str]:
    if got["intent"] != expected["intent"]:
        return False, f"intent {got['intent']} != {expected['intent']}"
    if expected.get("weight_g") is not None:
        if got.get("weight_g") is None or abs(got["weight_g"] - expected["weight_g"]) > 0.0005:
            return False, f"weight {got.get('weight_g')} != {expected['weight_g']}"
    if expected.get("delay_days") is not None and got.get("delay_days") != expected["delay_days"]:
        return False, f"days {got.get('delay_days')} != {expected['delay_days']}"
    return True, ""


def items_text(roman: bool, path: Path = PROMPTS) -> list[dict]:
    prompts = json.loads(path.read_text(encoding="utf-8"))
    return [{"id": p["id"], "lang": p["lang"], "text": p.get("roman") if roman else p["say"], "orders": p["orders"],
             "expected": p["expected"]} for p in prompts]


def items_audio() -> list[dict]:
    labels = AUDIO_DIR / "labels.csv"
    if not labels.exists():
        raise SystemExit(f"{labels} not found: record the prompts on /lab/voice first (see README, M6)")
    out = []
    with labels.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            exp = {"intent": row["expected_intent"]}
            if row.get("expected_weight_g"):
                exp["weight_g"] = float(row["expected_weight_g"])
            if row.get("expected_delay_days"):
                exp["delay_days"] = int(row["expected_delay_days"])
            out.append({"id": row["prompt_id"], "file": row["file"], "lang": row["lang"],
                        "orders": json.loads(row["orders"]), "expected": exp})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--audio", action="store_true")
    mode.add_argument("--text", action="store_true")
    ap.add_argument("--roman", action="store_true", help="with --text: use the romanised prompts")
    ap.add_argument("--fallback", action="store_true", help="skip Lyzr: measure the rule-based path")
    ap.add_argument("--set", type=Path, help="with --text: another prompts file, e.g. data/synth/voice_heldout.json")
    ap.add_argument("--no-hint", action="store_true", help="do not tell speech-to-text the language")
    args = ap.parse_args()
    if args.fallback:
        settings.LYZR_API_KEY = ""

    items = items_audio() if args.audio else items_text(args.roman, args.set or PROMPTS)
    engine = speech.get_speech() if args.audio else None
    rows, latencies = [], []
    with SessionLocal() as session:
        for it in items:
            t0 = time.perf_counter()
            stt = None
            if args.audio:
                wav = (AUDIO_DIR / it["file"]).read_bytes()
                wav, seconds = speech.to_wav16k(wav)
                stt = engine.transcribe(wav, None if args.no_hint else it["lang"])
                stt["seconds"] = round(seconds, 1)
                text = stt["text"]
            else:
                text = it["text"]
            out = vi.understand(session, transcript=text, shop_id=EVAL_SHOP, lang=None if args.audio else it["lang"],
                                orders=it["orders"], trigger="eval", stt=stt)
            ms = int((time.perf_counter() - t0) * 1000)
            latencies.append(ms)
            ok, why = score(it["expected"], out["intent"])
            rows.append({"id": it["id"], "lang": it["lang"], "ok": ok, "why": why, "mode": out["mode"],
                         "transcript": text, "intent": out["intent"]["intent"], "weight_g": out["intent"].get("weight_g"),
                         "reply": out["intent"]["reply_text"], "ms": ms})
            print(f"{'OK  ' if ok else 'MISS'} {it['id']:6} [{out['mode']:8}] {text[:60]!r:64} -> "
                  f"{out['intent']['intent']} {out['intent'].get('weight_g')} {why}")

    correct = sum(r["ok"] for r in rows)
    by_lang = {}
    for r in rows:
        b = by_lang.setdefault(r["lang"], [0, 0])
        b[0] += r["ok"]
        b[1] += 1
    latencies.sort()
    metrics = {
        "set": "audio" if args.audio else ((args.set.stem + "-") if args.set else "text-") + ("roman" if args.roman else "script"),
        "path": "fallback" if args.fallback else "lyzr",
        "n": len(rows), "correct": correct, "accuracy": round(correct / max(len(rows), 1), 3),
        "by_language": {k: f"{v[0]}/{v[1]}" for k, v in by_lang.items()},
        "modes": {m: sum(r["mode"] == m for r in rows) for m in {r["mode"] for r in rows}},
        "p95_latency_ms": latencies[int(0.95 * (len(latencies) - 1))] if latencies else None,
        "accept_m6": correct >= 18 if args.audio and len(rows) >= 20 else None,
        "misses": [{k: r[k] for k in ("id", "why", "transcript")} for r in rows if not r["ok"]],
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    results = json.loads(Path(RESULTS).read_text(encoding="utf-8")) if os.path.exists(RESULTS) else {}
    results.setdefault("voice", {})[f"{metrics['set']}/{metrics['path']}"] = metrics
    Path(RESULTS).write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in metrics.items() if k != "misses"}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
