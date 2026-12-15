"""The jury's metrics table (plan.md 9), built only from ml/eval/results.json (build.md 11: no number typed by hand).

    python -m ml.eval.metrics_table            # print the table
    python -m ml.eval.metrics_table --readme   # rewrite the table in README.md between the METRICS markers
The Control Room "Metrics" tab gets the same rows from GET /api/control/metrics.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

RESULTS = Path("ml/eval/results.json")
README = Path("README.md")
START, END = "<!-- METRICS:START -->", "<!-- METRICS:END -->"


def _pct(x: float | None) -> str | None:
    return None if x is None else f"{100 * x:.1f}%"


def rows(res: dict) -> list[dict]:
    out: list[dict] = []

    def add(key, metric, target, value, ok, source, detail, at=None, status=None):
        out.append({"key": key, "metric": metric, "target": target, "value": value,
                    "status": status or ("pass" if ok else "fail"), "source": source, "detail": detail, "at": at})

    sc = res.get("scale")
    if sc:
        src = "synthetic" if sc.get("synthetic") else "collected by team"
        add("scale_accuracy", "Scale reading accuracy (with agreement)", "≥ 98%", _pct(sc["accuracy_when_agreed"]),
            sc["accuracy_when_agreed"] >= 0.98, src, f"{sc['n']} photos; {sc.get('wrong_accepted', 0)} wrong readings accepted",
            sc.get("evaluated_at"))
        add("scale_agreement", "Agreement rate (both readers agree)", "≥ 90%", _pct(sc["agreement_rate"]),
            sc["agreement_rate"] >= 0.9, src, f"the other {_pct(sc['manual_rate'])} go to manual confirmation; reader A "
            f"{_pct(sc['reader_a_accuracy'])}, reader B {_pct(sc['reader_b_accuracy'])}", sc.get("evaluated_at"))
        add("weighin_p95", "p95 latency for a weigh-in (photo → reading)", "< 2 s",
            f"{sc['p95_latency_ms'] / 1000:.2f} s", sc["p95_latency_ms"] < 2000, src, f"{sc['n']} photos", sc.get("evaluated_at"))
    sl, held = res.get("slip"), res.get("slip_heldout")
    if sl:
        head = sl.get("agent") or sl["rules"]
        h = (held or {}).get("agent") or (held or {}).get("rules")
        add("slip_fields", "Refiner slip field accuracy", "≥ 95%", _pct(head["field_accuracy"]), head["field_accuracy"] >= 0.95,
            "synthetic", f"{sl['n']} slips, Slip Reader on Lyzr" + (f"; held out {held['n']}: {_pct(h['field_accuracy'])}" if h else ""),
            sl.get("at"))
    add("wer", "Speech recognition error rate (WER)", "below an off-the-shelf baseline", None, False, "collected by team",
        "not measured yet: needs 100 recorded code-mixed utterances per language", status="not_measured")
    vo = res.get("voice") or {}
    live = [v for k, v in vo.items() if k.startswith("voice_") and k.endswith("/lyzr")]
    if live:
        n = sum(v["n"] for v in live)
        acc = sum(v["correct"] if "correct" in v else round(v["accuracy"] * v["n"]) for v in live) / n
        fb = [v for k, v in vo.items() if k.startswith("voice_") and k.endswith("/fallback")]
        fbn = sum(v["n"] for v in fb)
        fba = (sum(round(v["accuracy"] * v["n"]) for v in fb) / fbn) if fbn else None
        add("intent", "Intent accuracy", "≥ 95%", _pct(acc), acc >= 0.95, "synthetic",
            f"{n} held-out typed karigar notes (hi, bn, kn; text, not audio), Voice Intent on Lyzr" + (f"; rules alone {_pct(fba)}" if fba is not None else ""),
            max(v.get("at", "") for v in live))
    wa = res.get("wastage")
    if wa:
        add("wastage", "Wastage discrepancy detection", "recall 0.9 at precision 0.8",
            f"recall {wa['recall']:.3f}, precision {wa['precision']:.3f}", wa["recall"] >= 0.9 and wa["precision"] >= 0.8,
            "synthetic", f"{wa['n_test']} returns, {wa['planted']} planted over-losses", wa.get("at"))
    ag = res.get("agent") or {}
    if ag:
        best = ag.get("live") or ag.get("replay") or ag.get("fallback")
        others = "; ".join(f"{m}: {_pct(v['closure_without_rescue'])} of {v['n']}" for m, v in ag.items() if v is not best)
        add("agent_closure", "Agent order closure without human rescue", "≥ 90%", _pct(best["closure_without_rescue"]),
            best["accept"], "synthetic", f"{best['n']} orders ({best['mode']}), injected no-reply / delay / mismatch / OCR fail; "
            f"median {best['median_tool_calls_per_order']:g} tool calls, {best['agent_runs_per_order']} agent runs per order"
            + (f"; code guard completed a skipped step in {best['orders_where_code_guard_filled_a_step']} orders"
               if best.get("orders_where_code_guard_filled_a_step") else "")
            + (f"; {others}" if others else ""), best.get("at"))
    return out


def load() -> dict:
    res = json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.exists() else {}
    return {"rows": rows(res), "raw": res}


def markdown(rs: list[dict]) -> str:
    mark = {"pass": "✅", "fail": "❌", "not_measured": "—"}
    lines = ["| Metric | Target | Result | Status | Data source | Detail |", "|---|---|---|---|---|---|"]
    for r in rs:
        lines.append(f"| {r['metric']} | {r['target']} | {r['value'] or 'not measured'} | {mark[r['status']]} | {r['source']} | {r['detail']} |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--readme", action="store_true")
    args = ap.parse_args()
    table = markdown(load()["rows"])
    if not args.readme:
        print(table)
        return
    text = README.read_text(encoding="utf-8")
    block = f"{START}\n_Generated by `python -m ml.eval.metrics_table --readme` from `ml/eval/results.json`._\n\n{table}\n{END}"
    if START in text:
        text = text[:text.index(START)] + block + text[text.index(END) + len(END):]
    else:
        text = text.replace("## M9 endpoints", f"## Evaluation results\n\n{block}\n\n## M9 endpoints", 1)
    README.write_text(text, encoding="utf-8")
    print("README metrics table updated")


if __name__ == "__main__":
    main()
