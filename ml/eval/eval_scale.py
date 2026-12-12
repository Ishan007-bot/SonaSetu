"""Scale-reading metrics -> ml/eval/results.json (build.md section 11).

    docker compose exec api python -m ml.eval.eval_scale                 # synthetic set
    docker compose exec api python -m ml.eval.eval_scale --set data/collected/scale --split test

Metrics:
  reader_a_accuracy / reader_b_accuracy   each reader alone, exact string match
  agreement_rate                          both agree on a well-formed reading (auto-accepted)
  accuracy_when_agreed                    of auto-accepted readings, how many are right
  wrong_accepted                          auto-accepted but wrong (the number that must stay 0)
  manual_rate                             sent to the user to type in
  p95_latency_ms                          photo -> result, both readers
"""
import argparse
import json
import os
import time
from datetime import datetime, timezone

import cv2
import numpy as np

from app.ml import scale_reader as sr
from ml.scale_ocr import dataset

RESULTS = "ml/eval/results.json"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", default=dataset.SYNTH_EVAL)
    ap.add_argument("--split", default=None, help="train|val|test (real photos only)")
    ap.add_argument("--no-b", action="store_true", help="skip PaddleOCR (reader A only)")
    ap.add_argument("--show-errors", action="store_true")
    args = ap.parse_args()

    samples = dataset.load(args.set)
    if args.split:
        samples = [s for s in samples if dataset.split_of(s.scale_model) == args.split]
    if not samples:
        raise SystemExit(f"no labelled photos in {args.set}")

    a_ok = b_ok = agreed = agreed_ok = 0
    lat = []
    errors = []
    for s in samples:
        img = cv2.imread(s.path)
        t = time.perf_counter()
        r = sr.read(img, s.box, use_b=not args.no_b)
        lat.append((time.perf_counter() - t) * 1000)
        a_ok += r.reader_a == s.reading
        b_ok += r.reader_b == s.reading
        if r.agreed:
            agreed += 1
            agreed_ok += r.reading_g == s.reading
        if r.reader_a != s.reading or (not args.no_b and r.reader_b != s.reading):
            errors.append((os.path.basename(s.path), s.reading, r.reader_a, r.reader_b))

    n = len(samples)
    metrics = {
        "set": args.set + (f" [{args.split}]" if args.split else ""),
        "synthetic": args.set.startswith("data/synth"),
        "n": n,
        "reader_a_accuracy": round(a_ok / n, 4),
        "reader_b_accuracy": None if args.no_b else round(b_ok / n, 4),
        "agreement_rate": None if args.no_b else round(agreed / n, 4),
        "accuracy_when_agreed": None if args.no_b or not agreed else round(agreed_ok / agreed, 4),
        "wrong_accepted": None if args.no_b else agreed - agreed_ok,
        "manual_rate": None if args.no_b else round(1 - agreed / n, 4),
        "p95_latency_ms": round(float(np.percentile(lat, 95)), 1),
        "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    results = {}
    if os.path.exists(RESULTS):
        with open(RESULTS, encoding="utf-8") as f:
            results = json.load(f)
    results["scale"] = metrics
    with open(RESULTS, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    print(json.dumps(metrics, indent=2))
    if args.show_errors:
        for e in errors:
            print("  %-16s truth=%-9s A=%-9s B=%s" % e)


if __name__ == "__main__":
    main()
