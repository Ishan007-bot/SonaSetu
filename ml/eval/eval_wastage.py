"""Wastage discrepancy detection -> ml/eval/results.json (plan.md 9: recall 0.9 at precision 0.8; M9 acceptance).

    docker compose exec api python -m ml.eval.eval_wastage              # 500 held-out returns, 10 explained
    docker compose exec api python -m ml.eval.eval_wastage --explain 0  # numbers only, no agent calls

As in real use, the model is fitted only on returns before the test window (the last 500 returns by date). Each
test return is then judged in date order against its karigar x process range, updated with every return before
it (never itself). A return is flagged when its loss is above the 95th percentile. Labels come from the generator
(data/synth/labels/wastage_returns.csv: 10% planted over-loss at 1.5-3x the karigar's rate). Synthetic data.

For a sample of flagged returns the Wastage Explainer runs for real (Lyzr, with its guard); the explanation must
pass the guard: only the given numbers, no word of blame, the usual range stated.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from app.agents import wastage_explainer
from app.db import SessionLocal
from app.domain import wastage
from app.ml import wastage_model as wm
from app.models import Order

LABELS = Path("data/synth/labels/wastage_returns.csv")
RESULTS = "ml/eval/results.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--test", type=int, default=500)
    ap.add_argument("--explain", type=int, default=10, help="flagged returns to explain with the live agent")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    labels = {r["code"]: r for r in csv.DictReader(LABELS.open(encoding="utf-8"))}
    with SessionLocal() as session:
        obs = [o for o in wastage.observations(session) if o["code"] in labels]
        obs.sort(key=lambda o: o["at"])
        train, test = obs[:-args.test], obs[-args.test:]
        d, groups = wastage.build_data(train)
        post = wm.gibbs(d, seed=args.seed)
        s = wm.summarise(post, d, seed=args.seed)
        gi = {g: i for i, g in enumerate(groups)}
        proc = dict(zip(wastage.PROCESSES, s["processes"]))

        seen = {}                                   # returns after the fit, per group, in date order
        tp = fp = fn = tn = 0
        rows = []
        for o in test:
            key = (o["karigar_id"], o["process"])
            prior = s["groups"][gi[key]] if key in gi else proc[o["process"]]
            ys = seen.get(key, [])
            mean, sd = wastage.range_from(prior["mu_logit"], prior["var_logit"], prior["sigma_logit"], ys)
            high = 1000 * float(wm.expit(mean + wastage.Z_FLAG * sd))
            ppt = 1000 * o["loss"] / o["issued"]
            z = (float(wm.to_y([o["loss"]], [o["issued"]])[0]) - mean) / sd
            flagged, planted = ppt > high, labels[o["code"]]["planted"] == "1"
            tp += flagged and planted
            fp += flagged and not planted
            fn += (not flagged) and planted
            tn += (not flagged) and not planted
            rows.append({"code": o["code"], "ppt": round(ppt, 1), "high": round(high, 1), "flagged": flagged,
                         "planted": planted, "z": z})
            seen.setdefault(key, []).append(float(wm.to_y([o["loss"]], [o["issued"]])[0]))

        recall = tp / max(tp + fn, 1)
        precision = tp / max(tp + fp, 1)
        print(f"test returns {len(test)} (planted {tp + fn}); flagged {tp + fp}: TP {tp} FP {fp} FN {fn} TN {tn}")
        print(f"recall {recall:.3f} (target 0.9)   precision {precision:.3f} (target 0.8)")
        # the same returns at other cut-offs: what flagging above the 80th..99th percentile would give
        from statistics import NormalDist
        sweep = []
        for pct in (80, 85, 90, 92.5, 95, 97.5, 99):
            zc = NormalDist().inv_cdf(pct / 100)
            t = sum(r["z"] > zc and r["planted"] for r in rows)
            f_ = sum(r["z"] > zc and not r["planted"] for r in rows)
            n_ = sum(r["planted"] for r in rows)
            sweep.append({"above_percentile": pct, "recall": round(t / max(n_, 1), 3),
                          "precision": round(t / max(t + f_, 1), 3), "flagged": t + f_})
            print(f"  flag above p{pct:<5} recall {sweep[-1]['recall']:.3f}  precision {sweep[-1]['precision']:.3f}  flagged {t + f_}")

        explained = []
        sample = [r for r in rows if r["flagged"]][: args.explain]
        for r in sample:
            order = session.query(Order).filter(Order.code == r["code"]).one()
            for lang in ("en", "kn") if len(explained) < 2 else ("en",):
                out = wastage_explainer.explain(session, order, lang, trigger="eval", fresh=True)
                problems = wastage_explainer.check({"explanation": out["explanation"], "next_step": out["next_step"]},
                                                   out["facts"])
                explained.append({"code": r["code"], "lang": lang, "mode": out["mode"], "guard_rejected": out["guard"],
                                  "final_passes_guard": not problems, "explanation": out["explanation"],
                                  "next_step": out["next_step"]})
                print(f"  {r['code']} [{lang} {out['mode']}{' after guard' if out['guard'] else ''}] {out['explanation'][:150]}")

    metrics = {
        "set": "synthetic", "n_train": len(train), "n_test": len(test), "planted": tp + fn,
        "tp": tp, "fp": fp, "fn": fn, "tn": tn, "recall": round(recall, 3), "precision": round(precision, 3),
        "accept": recall >= 0.9 and precision >= 0.8, "sweep": sweep,
        "explained": len(explained),
        "explanations_neutral": sum(e["final_passes_guard"] for e in explained),
        "explanations_live": sum(e["mode"] == "live" for e in explained),
        "rhat_max": max(s["rhat"].values()),
        "samples": explained[:4],
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    results = json.loads(Path(RESULTS).read_text(encoding="utf-8")) if os.path.exists(RESULTS) else {}
    results["wastage"] = metrics
    Path(RESULTS).write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in metrics.items() if k != "samples"}, indent=2))


if __name__ == "__main__":
    main()
