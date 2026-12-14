"""Refiner slip field accuracy (plan.md 6: >= 95% on 60 slips; build.md 6.3 and 12; M10).

    python -m data.synth.slips --n 60 --seed 7                  # render the set (once)
    python -m ml.eval.eval_slip                                 # OCR (cached) + rules + live Slip Reader
    python -m ml.eval.eval_slip --rules-only                    # no Lyzr calls

A field counts as right when it equals the printed value: weights to the milligram, fineness exactly, dates as
dates, names and lot numbers ignoring case, spaces and punctuation. The headline is over the 7 fields in build.md's
Slip Reader schema; the period (2 more fields) is reported beside it. Writes ml/eval/results.json["slip"].
"""
from __future__ import annotations

import argparse
import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path

from app.agents import slip_reader
from app.db import SessionLocal
from app.ml import slip_ocr

SPEC = ("refiner_name", "lot_no", "date", "gross_weight_g", "fineness_ppt", "fine_weight_g", "customer_name")
EXTRA = ("period_start", "period_end")
RESULTS = Path("ml/eval/results.json")


def norm(k: str, v) -> str | None:
    if v in (None, ""):
        return None
    if k in ("gross_weight_g", "fine_weight_g"):
        return f"{float(v):.3f}"
    if k == "fineness_ppt":
        return f"{float(v):g}"
    return re.sub(r"[^a-z0-9]", "", str(v).lower())


def score(rows: list[dict], fields) -> dict:
    per = {k: sum(r["ok"][k] for r in rows) / len(rows) for k in fields}
    return {"field_accuracy": round(sum(per.values()) / len(per), 4), "per_field": {k: round(v, 3) for k, v in per.items()},
            "all_fields_right": round(sum(all(r["ok"][k] for k in fields) for r in rows) / len(rows), 3)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default="data/synth/slips")
    ap.add_argument("--rules-only", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--key", default="slip", help="results.json key; use slip_heldout for a set the rules never saw")
    args = ap.parse_args()
    base = Path(args.set)
    labels = json.loads((base / "labels.json").read_text(encoding="utf-8"))
    if args.limit:
        labels = labels[: args.limit]
    cache_p = base / "ocr_cache.json"
    cache = json.loads(cache_p.read_text(encoding="utf-8")) if cache_p.exists() else {}
    ocr_ms = []
    for lab in labels:
        if lab["file"] not in cache:
            o = slip_ocr.read_lines((base / lab["file"]).read_bytes())
            cache[lab["file"]] = o
            ocr_ms.append(o["ms"])
    cache_p.write_text(json.dumps(cache), encoding="utf-8")

    out: dict = {"set": "synthetic (rendered and photographed from templates)", "path": base.as_posix(), "n": len(labels)}
    for mode in (["rules"] if args.rules_only else ["rules", "agent"]):
        rows, modes, lat = [], {}, []
        with SessionLocal() as session:
            for lab in labels:
                lines = cache[lab["file"]]["lines"]
                if mode == "rules":
                    got = slip_reader.parse(lines)
                else:
                    t0 = time.perf_counter()
                    r = slip_reader.read(session, lines, trigger="eval")
                    lat.append(int((time.perf_counter() - t0) * 1000))
                    got, modes[r["mode"]] = r["fields"], modes.get(r["mode"], 0) + 1
                ok = {k: norm(k, got.get(k)) == norm(k, lab[k]) for k in SPEC + EXTRA}
                rows.append({"file": lab["file"], "layout": lab["layout"], "ok": ok,
                             "wrong": {k: [got.get(k), lab[k]] for k in ok if not ok[k]}})
        s = {**score(rows, SPEC), "with_period": score(rows, SPEC + EXTRA)["field_accuracy"],
             "period_fields": score(rows, EXTRA)["per_field"],
             "misses": [r for r in rows if r["wrong"]][:12]}
        if mode == "agent":
            s["modes"] = modes
            s["latency_ms_p95"] = sorted(lat)[int(0.95 * (len(lat) - 1))] if lat else None
        out[mode] = s
        print(f"{mode:5}: field accuracy {s['field_accuracy']:.3f} (7 build.md fields; target 0.95)   "
              f"with period {s['with_period']:.3f}   all fields right {s['all_fields_right']:.3f}"
              + (f"   modes {modes}" if mode == "agent" else ""))
        for r in s["misses"][:6]:
            print("   ", r["file"], r["layout"], r["wrong"])
    head = out.get("agent", out["rules"])
    out["accept"] = head["field_accuracy"] >= 0.95
    out["ocr_ms_p95"] = sorted(ocr_ms)[int(0.95 * (len(ocr_ms) - 1))] if ocr_ms else None
    out["at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    res = json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.exists() else {}
    res[args.key] = out
    RESULTS.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print("accept:", out["accept"])


if __name__ == "__main__":
    main()
