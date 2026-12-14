"""voice.received -> Voice Intent Agent (build.md 6.4, 7.4, 7.5).

transcript -> number normaliser -> context from the ledger -> Lyzr Voice Intent Agent (rule-based fallback)
-> guard -> answer. The guard enforces in code what the prompt asks: a weight must be one of the numbers
actually spoken, and an order must be one of the speaker's open orders. Every run is written to
agent_runs / agent_steps (the Control Room reads these in M7).
"""
from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import events
from app.agents import fallbacks, lyzr_client
from app.agents.contracts import VoiceIntent
from app.ml import numbers
from app.models import AgentRun, AgentStep, LedgerEntry, Order, Shop

OPEN_STATUSES = ("issued", "in_progress", "returned", "draft")
# what the speaker is most likely confirming: the last gold movement on the order
CONFIRMABLE = ("ISSUE", "RETURN_PIECE", "RETURN_SCRAP")
WEIGHT_TOLERANCE_G = 0.0005


def order_context(session: Session, shop_id: uuid.UUID, karigar_id: uuid.UUID | None = None,
                  order_code: str | None = None) -> list[dict]:
    q = select(Order).where(Order.shop_id == shop_id, Order.status.in_(OPEN_STATUSES))
    if karigar_id:
        q = q.where(Order.karigar_id == karigar_id)
    if order_code:
        q = q.where(Order.code == order_code)
    out = []
    for o in session.scalars(q.order_by(Order.code)).all():
        moves = session.scalars(select(LedgerEntry).where(LedgerEntry.order_id == o.id,
                                                          LedgerEntry.kind.in_(CONFIRMABLE))
                                .order_by(LedgerEntry.seq)).all()
        last = moves[-1] if moves else None
        out.append({"code": o.code, "design": o.design, "process": o.process, "status": o.status,
                    "due_date": o.due_date.isoformat() if o.due_date else None,
                    "expected_weight_g": round(last.gross_mg / 1000, 3) if last else None,
                    "expected_kind": last.kind if last else None,
                    # every recorded movement: a karigar may confirm the issue weight after the return
                    "movements": [{"kind": m.kind, "weight_g": round(m.gross_mg / 1000, 3)} for m in moves]})
    return out[:12]


def build_message(transcript: str, lang: str | None, speaker: str, orders: list[dict],
                  replying_to: dict | None = None) -> dict:
    lang = lang or numbers.detect_script_language(transcript) or "hi"
    exclude = {int(o["code"].split("-")[-1]) for o in orders if o.get("code") and o["code"].split("-")[-1].isdigit()}
    cands = [c for c in numbers.weight_candidates(transcript, lang, exclude=exclude)
             # a lone small number word with no unit or decimal ("एक दूसरे सेठ", "two pieces") is a count, not a weight
             if not (c.unit is None and c.source == "words" and c.grams == c.grams.to_integral_value() and c.grams < 10)]
    return {
        "transcript": transcript,
        "language_hint": lang,
        "speaker": speaker,
        "CONTEXT": {"open_orders": orders},
        "NUMBER_CANDIDATES": [c.as_dict() for c in cands],
        "DELAY_DAYS": numbers.delay_days(transcript, lang),
        **({"REPLYING_TO": replying_to} if replying_to else {}),
    }


def guard(data: dict, message: dict) -> tuple[dict, list[str]]:
    """Hold the agent to its rules in code. Returns the corrected answer and what was corrected."""
    notes: list[str] = []
    data = dict(data)
    grams = [c["grams"] for c in message["NUMBER_CANDIDATES"]]
    if data.get("weight_g") is not None and not any(abs(data["weight_g"] - g) <= WEIGHT_TOLERANCE_G for g in grams):
        notes.append(f"weight {data['weight_g']} was not spoken; removed")
        data["weight_g"] = None
        data["confidence"] = min(data.get("confidence", 0.5), 0.4)
    codes = {o["code"] for o in message["CONTEXT"]["open_orders"]}
    if data.get("order_code") and data["order_code"] not in codes:
        notes.append(f"order {data['order_code']} is not an open order of this speaker; removed")
        data["order_code"] = None
    if data.get("order_code") is None and len(codes) == 1:
        data["order_code"] = next(iter(codes))
    order = next((o for o in message["CONTEXT"]["open_orders"] if o["code"] == data.get("order_code")), None)
    weights = [(m["kind"], m["weight_g"]) for m in (order or {}).get("movements", [])]
    if order and not weights and order.get("expected_weight_g") is not None:
        weights = [(order.get("expected_kind"), order["expected_weight_g"])]
    expected, kind = (weights[-1][1], weights[-1][0]) if weights else (None, None)
    if data.get("weight_g") is not None and weights:
        hit = next(((k, w) for k, w in reversed(weights) if abs(data["weight_g"] - w) <= WEIGHT_TOLERANCE_G), None)
        if hit:
            kind, expected = hit
        else:                       # compare with the movement of the same size class (issue vs scrap)
            kind, expected = min(weights, key=lambda kw: abs(kw[1] - data["weight_g"]))
        data["matches_expected"] = hit is not None
        data["difference_mg"] = round((data["weight_g"] - expected) * 1000)
        if data["intent"] == "confirm_weight" and not data["matches_expected"]:
            notes.append("spoken weight differs from the ledger; treated as a dispute")
            data["intent"] = "dispute_weight"
    else:
        data["matches_expected"] = None
        data["difference_mg"] = None
    data["expected_kind"] = kind
    data["expected_weight_g"] = expected
    return data, notes


def understand(session: Session, *, transcript: str, shop_id: uuid.UUID, lang: str | None = None,
               speaker: str = "karigar", karigar_id: uuid.UUID | None = None, order_code: str | None = None,
               orders: list[dict] | None = None, trigger: str = "voice.received",
               stt: dict | None = None, replying_to: dict | None = None) -> dict:
    t0 = time.perf_counter()
    orders = orders if orders is not None else order_context(session, shop_id, karigar_id, order_code)
    message = build_message(transcript, lang, speaker, orders, replying_to)
    run = AgentRun(id=uuid.uuid4(), agent="voice_intent", trigger=trigger,
                   order_id=None, input=message, mode=None, ok=None, status="done",
                   shop_id=shop_id if session.get(Shop, shop_id) is not None else None,   # eval uses a made-up id
                   started_at=datetime.now(timezone.utc))
    session.add(run)
    session.flush()
    steps: list[tuple[str, dict, dict]] = []
    if stt:
        steps.append(("speech.transcribe", {"engine": stt.get("engine"), "seconds": stt.get("seconds")},
                      {"text": transcript, "lang": stt.get("lang"), "conf": stt.get("conf")}))
    steps.append(("numbers.normalise", {"lang": message["language_hint"]},
                  {"candidates": message["NUMBER_CANDIDATES"], "delay_days": message["DELAY_DAYS"]}))

    res = lyzr_client.chat("voice_intent", message, session_id=f"voice-{run.id}", user_id=f"sonasetu:{shop_id}",
                           contract=VoiceIntent, fallback=fallbacks.voice_intent)
    steps.append((f"lyzr.voice_intent" if res.mode == "live" else f"{res.mode}.voice_intent",
                  {"attempts": res.attempts}, {"error": res.error, "ms": res.latency_ms}))
    data, notes = guard(res.data, message)
    if replying_to and replying_to.get("asks") in ("confirm_weight", "confirm_disputed_weight"):
        # a plain "haan" / "na" answering our own yes-or-no question: the question gives it its meaning, so the
        # answer does not depend on how the model reads a one-word note
        code = data.get("order_code") or replying_to.get("order_code")
        if fallbacks.is_bare_yes(transcript) and (data["intent"] != "confirm_weight" or data.get("weight_g") is not None):
            data = {**data, "intent": "confirm_weight", "weight_g": None, "order_code": code,
                    "confidence": max(data.get("confidence", 0.5), 0.8)}
            notes.append(f"a plain yes to our question ({replying_to['asks']}); read as confirm_weight")
        elif fallbacks.is_bare_no(transcript) and (data["intent"] != "dispute_weight" or data.get("weight_g") is not None):
            data = {**data, "intent": "dispute_weight", "weight_g": None, "order_code": code,
                    "confidence": max(data.get("confidence", 0.5), 0.8)}
            notes.append(f"a plain no to our question ({replying_to['asks']}); read as dispute_weight")
    if replying_to and replying_to.get("asks") == "approve_settlement":
        # our question was "say haan to approve": a plain yes / no answers it, whatever the model made of one word
        code = data.get("order_code") or replying_to.get("order_code")
        if fallbacks.is_bare_yes(transcript) and data["intent"] != "approve_settlement":
            data = {**data, "intent": "approve_settlement", "weight_g": None, "order_code": code,
                    "confidence": max(data.get("confidence", 0.5), 0.8)}
            notes.append("a plain yes to the settlement question; read as approve_settlement")
        elif fallbacks.is_bare_no(transcript) and data["intent"] != "reject_settlement":
            data = {**data, "intent": "reject_settlement", "weight_g": None, "order_code": code,
                    "confidence": max(data.get("confidence", 0.5), 0.8)}
            notes.append("a plain no to the settlement question; read as reject_settlement")
    if notes:
        steps.append(("guard", {}, {"corrected": notes}))

    # the order this note is about, for the Control Room
    code = data.get("order_code")
    if code:
        run.order_id = session.scalar(select(Order.id).where(Order.code == code))
    run.output = {**data, "guard": notes, "error": res.error}
    run.mode = res.mode
    run.ok = data["intent"] != "other"
    run.latency_ms = int((time.perf_counter() - t0) * 1000)
    for tool, args, result in steps:
        session.add(AgentStep(run_id=run.id, tool=tool, args=args, result=result))
    session.commit()
    events.publish("agent.run", {"run_id": str(run.id), "agent": "voice_intent", "mode": res.mode,
                                 "intent": data["intent"], "order_code": code, "status": "done",
                                 "shop_id": str(run.shop_id) if run.shop_id else None, "ok": run.ok,
                                 "trigger": trigger, "latency_ms": run.latency_ms,
                                 "summary": f"{data['intent']}: {data.get('reply_text', '')}"})
    return {"run_id": str(run.id), "mode": res.mode, "error": res.error, "latency_ms": run.latency_ms,
            "agent_ms": res.latency_ms, "intent": data, "guard": notes,
            "candidates": message["NUMBER_CANDIDATES"], "delay_days": message["DELAY_DAYS"],
            "language": message["language_hint"], "context": orders}


