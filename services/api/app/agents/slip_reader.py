"""Slip Reader (build.md 6.3 and 7.4; M10).

OCR lines (text + position) from a refiner's slip -> the Lyzr Slip Reader agent extracts the fields -> a guard keeps
only values that are actually printed on the slip (digits copied, never computed) -> code validates them
(domain/allocation.py). If Lyzr is unreachable or a field fails the guard, the rule-based reader below fills it:
it finds a label ("Gross", "Fineness", "Fine gold", "Lot", "Date", "Customer", "Period") and takes the value printed
beside it or under it, by position.
"""
from __future__ import annotations

import re
import time
import uuid
from datetime import date, datetime, timezone

from sqlalchemy.orm import Session

from app import events
from app.agents import lyzr_client
from app.agents.contracts import SlipFields
from app.ml import slip_ocr
from app.models import AgentRun, AgentStep

FIELDS = ("refiner_name", "lot_no", "date", "customer_name", "gross_weight_g", "fineness_ppt", "fine_weight_g",
          "period_start", "period_end")
NUM3 = re.compile(r"(?<![\d.])(\d{1,5}\.\d{3})(?![\d])")
INT3 = re.compile(r"(?<![\d.])(\d{3})(?:\.(\d))?(?![\d])")
LOT = re.compile(r"\b([A-Z]{2,4}\s?/\s?\d{4}\s?/\s?\d{3,5})\b")
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                      "dec"], start=1)}
# 13-08-2026, 09/11/2026, 06 Oct 2026; OCR also gives "06Oct2026" and "15 0ct 2026" (zero for O)
DATE = re.compile(r"(\d{1,2})\s*[-/.]\s*(\d{1,2})\s*[-/.]\s*(\d{4})|(\d{1,2})\s*([A-Za-z0][A-Za-z]{2})[a-z]*\s*(\d{4})")


# ---------------------------------------------------------------- parsing helpers
def dates_in(text: str) -> list[str]:
    out = []
    for m in DATE.finditer(text):
        try:
            if m.group(1):
                d = date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            else:
                d = date(int(m.group(6)), MONTHS[m.group(5).lower()[:3].replace("0", "o")], int(m.group(4)))
            out.append(d.isoformat())
        except (ValueError, KeyError):
            continue
    return out


def _cy(l: dict) -> float:
    return l["box"][1] + l["box"][3] / 2


def _after_label(text: str, label: re.Pattern) -> str:
    m = label.search(text)
    return text[m.end():] if m else text


def _value_near(lines: list[dict], label: re.Pattern, value: re.Pattern, *, exclude: re.Pattern | None = None,
                below: bool = False):
    """The value printed beside a label (same line first, then the nearest line to its right, then under it)."""
    for l in lines:
        if not label.search(l["text"]) or (exclude and exclude.search(l["text"])):
            continue
        own = value.search(_after_label(l["text"], label))
        if own:
            return own, l
        x0, y0, w, h = l["box"]
        right = [c for c in lines if c is not l and c["box"][0] > x0 + w * 0.5 and value.search(c["text"])
                 and abs(_cy(c) - _cy(l)) < 2.2 * max(h, c["box"][3])
                 and not (exclude and exclude.search(c["text"]))]
        if right:
            c = min(right, key=lambda c: (abs(_cy(c) - _cy(l)), c["box"][0]))
            return value.search(c["text"]), c
        if below:
            under = [c for c in lines if c is not l and _cy(c) > _cy(l) and value.search(c["text"])
                     and c["box"][0] < x0 + w and c["box"][0] + c["box"][2] > x0 - 0.05]
            if under:
                c = min(under, key=lambda c: _cy(c))
                return value.search(c["text"]), c
    return None, None


L_GROSS = re.compile(r"\bgross\b", re.I)
L_FINE = re.compile(r"\bfine\s*(gold|wt|weight)\b", re.I)
L_FINENESS = re.compile(r"\bfineness\b|\bpurity\b", re.I)
L_DATE = re.compile(r"^\W*date\b", re.I)
L_CUSTOMER = re.compile(r"\b(customer|received\s*from|party|name)\b", re.I)
L_PERIOD = re.compile(r"\b(period|work\s*period)\b", re.I)
L_FROM, L_TO = re.compile(r"^\W*from\b", re.I), re.compile(r"^\W*to\b", re.I)
NOT_FINE = re.compile(r"credited|fineness", re.I)
NAME = re.compile(r"[A-Za-z][A-Za-z .'-]{2,}")


def parse(lines: list[dict]) -> dict:
    """The rule-based reader: labels and positions only, no model."""
    f: dict = dict.fromkeys(FIELDS)
    text = "\n".join(l["text"] for l in lines)
    if lines:
        top = [l for l in lines if l.get("row", 0) == lines[0].get("row", 0)]
        f["refiner_name"] = max(top, key=lambda l: l["box"][3])["text"].strip(" :|")
    m = LOT.search(text.upper())
    if m:
        f["lot_no"] = re.sub(r"\s", "", m.group(1))
    m, _ = _value_near(lines, L_GROSS, NUM3)
    if m:
        f["gross_weight_g"] = float(m.group(1))
    m, _ = _value_near(lines, L_FINE, NUM3, exclude=NOT_FINE)
    if m:
        f["fine_weight_g"] = float(m.group(1))
    m, _ = _value_near(lines, L_FINENESS, INT3, below=True)
    if m:
        f["fineness_ppt"] = float(m.group(1) + (f".{m.group(2)}" if m.group(2) else ""))
    m, c = _value_near(lines, L_DATE, DATE)
    if m:
        ds = dates_in(m.group(0))
        f["date"] = ds[0] if ds else None
    m, c = _value_near(lines, L_CUSTOMER, NAME)
    if m:
        f["customer_name"] = m.group(0).strip(" .:-")
    for l in lines:
        if L_PERIOD.search(l["text"]):
            ds = dates_in(_after_label(l["text"], L_PERIOD))
            if len(ds) < 2:
                near = [c for c in lines if c is not l and abs(_cy(c) - _cy(l)) < 2 * l["box"][3]
                        and c["box"][0] > l["box"][0]]
                ds = [d for c in sorted(near, key=lambda c: c["box"][0]) for d in dates_in(c["text"])]
            if len(ds) >= 2:
                f["period_start"], f["period_end"] = ds[0], ds[1]
                break
    if not f["period_start"]:
        a, _ = _value_near(lines, L_FROM, DATE)
        b, _ = _value_near(lines, L_TO, DATE)
        if a and b:
            f["period_start"], f["period_end"] = dates_in(a.group(0))[0], dates_in(b.group(0))[0]
    _repair_triple(f, text)
    return f


def _repair_triple(f: dict, text: str) -> None:
    """If gross x fineness / 1000 != fine, look for the printed triple that does agree (labels misread)."""
    g, n, fi = f["gross_weight_g"], f["fineness_ppt"], f["fine_weight_g"]
    if g and n and fi and abs(g * n / 1000 - fi) <= 0.005 * fi:
        return
    weights = sorted({float(x) for x in NUM3.findall(text)})
    purities = sorted({float(a + (f".{b}" if b else "")) for a, b in INT3.findall(text) if 300 <= int(a) <= 999})
    for gg in reversed(weights):
        for nn in purities:
            for ff in weights:
                if ff < gg and abs(gg * nn / 1000 - ff) <= 0.0015 * ff:
                    f["gross_weight_g"], f["fineness_ppt"], f["fine_weight_g"] = gg, nn, ff
                    return


# ---------------------------------------------------------------- guard: only what is printed
def _squash(s: str) -> str:
    return re.sub(r"[\s|:]", "", s).lower()


def printed(field: str, value, text: str) -> bool:
    if value in (None, ""):
        return True
    t = _squash(text)
    if field in ("gross_weight_g", "fine_weight_g"):
        return f"{float(value):.3f}" in t
    if field == "fineness_ppt":
        v = float(value)
        return (f"{v:.0f}" in t and v == int(v)) or f"{v:.1f}" in t
    if field in ("date", "period_start", "period_end"):
        return value in dates_in(text)
    if field == "lot_no":
        return _squash(str(value)) in t
    words = [w for w in re.findall(r"[a-z]+", str(value).lower()) if len(w) > 1]
    return bool(words) and all(w in t for w in words)


def guard(answer: dict, rules: dict, text: str) -> tuple[dict, dict, list[str]]:
    """Keep each model value only if it is printed on the slip; otherwise the rule reader's, if that is printed."""
    out, source, notes = {}, {}, []
    for k in FIELDS:
        v = answer.get(k)
        if v not in (None, "") and printed(k, v, text):
            out[k], source[k] = v, "agent"
        elif rules.get(k) not in (None, "") and printed(k, rules[k], text):
            out[k], source[k] = rules[k], "rules"
            if v not in (None, ""):
                notes.append(f"{k}: agent gave {v!r}, not on the slip; used {rules[k]!r}")
        else:
            out[k], source[k] = None, None
            if v not in (None, ""):
                notes.append(f"{k}: agent gave {v!r}, not on the slip; left blank")
    # The weights: both may be printed yet swapped (a model reading "Gross" and "Fine" across the wrong column).
    # If the agent's triple fails gross x fineness / 1000 = fine but the rule reader's printed triple holds, the
    # rule reader read the table right; a slip whose own arithmetic is off (both fail) is left for the checks.
    if not _adds_up(out) and _adds_up(rules) and all(printed(k, rules[k], text) for k in TRIPLE):
        for k in TRIPLE:
            if out[k] != rules[k]:
                notes.append(f"{k}: agent gave {out[k]!r}; gross x fineness did not give fine, used {rules[k]!r}")
                out[k], source[k] = rules[k], "rules"
    return out, source, notes


TRIPLE = ("gross_weight_g", "fineness_ppt", "fine_weight_g")


def _adds_up(f: dict) -> bool:
    try:
        g, n, fi = (float(f[k]) for k in TRIPLE)
    except (TypeError, ValueError, KeyError):
        return False
    return fi > 0 and abs(g * n / 1000 - fi) <= 0.005 * fi


# ---------------------------------------------------------------- the agent call
def read(session: Session, lines: list[dict], *, photo_id: uuid.UUID | None = None, trigger: str = "refiner.slip",
         ocr_ms: int | None = None) -> dict:
    text = "\n".join(l["text"] for l in lines)
    rules = parse(lines)
    msg = {"lines": [{"text": l["text"], "row": l.get("row"), "box": l["box"]} for l in lines]}
    t0 = time.perf_counter()
    run = AgentRun(id=uuid.uuid4(), agent="slip_reader", trigger=trigger, input={"photo_id": str(photo_id) if photo_id
                   else None, "lines": len(lines)}, status="running", started_at=datetime.now(timezone.utc))
    session.add(run)
    session.commit()
    events.publish("agent.run", {"run_id": str(run.id), "agent": "slip_reader", "trigger": trigger,
                                 "status": "running"})
    res = lyzr_client.chat("slip_reader", msg, session_id=f"slip-{run.id}", user_id="sonasetu:refiner",
                           contract=SlipFields, fallback=lambda _m: rules)
    fields, source, notes = guard(res.data, rules, text)
    if res.mode == "fallback":
        source = {k: ("rules" if v is not None else None) for k, v in fields.items()}
    run = session.get(AgentRun, run.id)
    run.output = {"fields": fields, "source": source, "guard": notes, "error": res.error}
    run.mode, run.ok, run.status = res.mode, True, "done"
    run.latency_ms = int((time.perf_counter() - t0) * 1000)
    run.finished_at = datetime.now(timezone.utc)
    session.add(AgentStep(run_id=run.id, tool="ocr.paddle", args={"photo_id": str(photo_id) if photo_id else None},
                          result={"lines": len(lines), "ms": ocr_ms}))
    session.add(AgentStep(run_id=run.id, tool=f"{'lyzr' if res.mode == 'live' else res.mode}.slip_reader", args={},
                          result={"error": res.error, "ms": res.latency_ms}))
    if notes:
        session.add(AgentStep(run_id=run.id, tool="guard", args={}, result={"replaced": notes}))
    session.commit()
    events.publish("agent.run", {"run_id": str(run.id), "agent": "slip_reader", "mode": res.mode, "status": "done",
                                 "ok": True, "trigger": trigger, "latency_ms": run.latency_ms,
                                 "summary": f"lot {fields.get('lot_no')} · {fields.get('fine_weight_g')} g fine"})
    return {"fields": fields, "source": source, "mode": res.mode, "guard": notes, "run_id": str(run.id),
            "error": res.error}


def read_photo(session: Session, data: bytes, *, photo_id: uuid.UUID | None = None) -> dict:
    o = slip_ocr.read_lines(data)
    return {**read(session, o["lines"], photo_id=photo_id, ocr_ms=o["ms"]), "lines": o["lines"], "ocr_ms": o["ms"],
            "size": o["size"]}
