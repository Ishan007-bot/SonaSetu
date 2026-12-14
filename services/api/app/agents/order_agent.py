"""Order Agent (build.md 7.4, 7.5; M7): one event in, tool calls out, every step on the Control Room.

How the tools are called. Lyzr's own tool calling needs the API on a public URL (build.md 7.1 step 2: a tunnel
during development). Until then the agent asks for tools in its answer and this loop runs them:

    turn 1  agent: {"tool_calls": [{"tool": "get_order", ...}]}     -> code runs get_order, sends the result back
    turn 2  agent: {"tool_calls": [request_challan, send_message]}  -> code runs both
    turn 3  agent: {"final": {"summary": ..., "actions": [...]}}

The agent decides what to call and why; code runs the call, checks it and logs it. Both doors use the same
functions in tools.py, so the trace and the rules are the same either way.

If Lyzr fails on a turn, the rest of the run uses the rule-based plan (build.md 7.5) and the run is marked
"fallback". In DEMO_SAFE_MODE=replay, recorded answers are keyed on the event and the turn, not on ids.
"""
from __future__ import annotations

import json
import time
import uuid
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import events
from app.agents import lyzr_client, tools
from app.agents.contracts import OrderTurn
from app.models import AgentRun, LedgerEntry, Order

MAX_TURNS = 5
EVENTS = {
    "order.created": "a new order was created (draft, gold not issued yet)",
    "ledger.ISSUE": "gold was just issued to the karigar and sealed in the ledger",
    "ledger.RETURN_PIECE": "the finished piece came back and was weighed",
    "ledger.RETURN_SCRAP": "scrap and filings came back and were weighed",
    "followup.due": "a follow-up you scheduled is due",
}


def _compact(result: dict, limit: int = 1400) -> dict:
    """Tool results as the agent sees them: whole when small, else the head of each list."""
    text = json.dumps(result, ensure_ascii=False, default=str)
    if len(text) <= limit:
        return result
    out = {}
    for k, v in result.items():
        out[k] = v[:6] if isinstance(v, list) else v
    return out


def build_message(run_id: uuid.UUID, event: dict, history: list[dict], turn: int) -> dict:
    return {
        "run_id": str(run_id),
        "EVENT": event,
        "TODAY": date.today().isoformat(),
        "TOOLS": tools.catalogue(),
        "TURN": turn,
        "MAX_TURNS": MAX_TURNS,
        "RESULTS_SO_FAR": [{"tool": h["tool"], "args": h["args"], "result": _compact(h["result"])} for h in history],
    }


def replay_key(event: dict, history: list[dict], turn: int) -> dict:
    """Stable across runs: event type and order, the turn, and which tools already ran and whether they worked."""
    return {"event": event.get("type"), "order": event.get("order_code"), "turn": turn,
            "done": [[h["tool"], h["result"].get("ok")] for h in history]}


# ---------------------------------------------------------------- rule-based plan (build.md 7.5, fallback column)
REQUIRED = {"ledger.RETURN_PIECE": [("propose_settlement", {})]}


def _due_check_hours(order: dict) -> float | None:
    days = order.get("days_to_due")
    if days is None or days <= 2:
        return None
    return float((days - 2) * 24)


def fallback(message: dict) -> dict:
    """The same turn-by-turn answer the agent gives, from fixed rules."""
    ev, hist = message["EVENT"], message["RESULTS_SO_FAR"]
    code, kind = ev.get("order_code"), ev.get("type")
    done = {h["tool"] for h in hist}
    order = next((h["result"] for h in hist if h["tool"] == "get_order" and h["result"].get("ok")), None)

    def final(summary: str, nxt: int = 24) -> dict:
        return {"tool_calls": [], "final": {"summary": summary, "next_check_hours": nxt, "needs_human": False,
                                            "actions": [{"tool": h["tool"], "why": "rule"} for h in hist]}}

    def calls(*items) -> dict:
        return {"tool_calls": [{"tool": t, "args": {"order_code": code, **a}, "why": w} for t, a, w in items],
                "final": None}

    if "get_order" not in done:
        return calls(("get_order", {}, "read the order before acting"))
    if kind == "ledger.ISSUE":
        if "request_challan" not in done:
            return calls(("request_challan", {"kind": "ISSUE"}, "Rule 55: a challan travels with the gold"),
                         ("send_message", {"to": "karigar", "template": "issue_notice"},
                          "tell the karigar the weight and ask for a yes"))
        if "schedule_followup" not in done:
            return calls(("schedule_followup", {"in_hours": 24, "purpose": "weight not confirmed"},
                          "check for the karigar's confirmation tomorrow"))
        return final(f"{code}: challan ready, karigar told the weight in their language, check in 24 h.")
    if kind == "order.created":
        h = _due_check_hours(order or {})
        if "schedule_followup" not in done and h:
            return calls(("schedule_followup", {"in_hours": h, "purpose": "due in 2 days"},
                          "check progress two days before the due date"))
        return final(f"{code}: draft noted; due-date check scheduled." if h else f"{code}: draft noted.")
    if kind in ("ledger.RETURN_PIECE", "ledger.RETURN_SCRAP"):
        if "send_message" not in done:
            items = [("send_message", {"to": "karigar", "template": "return_noted"}, "thank the karigar")]
            if kind == "ledger.RETURN_PIECE" and "request_challan" not in done:
                items.insert(0, ("request_challan", {"kind": "RETURN_PIECE"}, "challan for the goods coming back"))
            return calls(*items)
        if kind == "ledger.RETURN_PIECE" and "propose_settlement" not in done:
            return calls(("propose_settlement", {}, "the piece is back: put the settlement up for both to approve"))
        return final(f"{code}: return recorded, acknowledged, and the settlement put up for approval.")
    if kind == "followup.due":
        issue = next((t for t in (order or {}).get("timeline", []) if t["kind"] == "ISSUE"), None)
        confirmed = issue is not None and issue.get("karigar_confirmation") is not None
        if "send_message" not in done:
            tpl = "confirm_reminder" if (order or {}).get("status") == "issued" and not confirmed else "due_reminder"
            return calls(("send_message", {"to": "karigar", "template": tpl}, "the scheduled check"))
        return final(f"{code}: reminder sent.")
    return final(f"{code}: nothing to do for {kind}.", 0)


# ---------------------------------------------------------------- one run
def describe(session: Session, event_type: str, order: Order, entry: LedgerEntry | None = None) -> dict:
    ev = {"type": event_type, "what": EVENTS.get(event_type, event_type), "order_code": order.code,
          "status": order.status, "due_date": order.due_date.isoformat() if order.due_date else None}
    if entry is not None:
        ev["entry"] = {"seq": entry.seq, "kind": entry.kind, "gross_g": f"{entry.gross_mg / 1000:.3f}",
                       "purity_ppt": entry.purity_ppt, "hash": entry.hash[:12]}
    return ev


def run(session: Session, event_type: str, order_id: uuid.UUID, *, entry_id: int | None = None,
        trigger: str | None = None) -> dict:
    order = session.get(Order, order_id)
    if order is None:
        return {"ok": False, "error": "order not found"}
    entry = session.get(LedgerEntry, entry_id) if entry_id else None
    event = describe(session, event_type, order, entry)
    t0 = time.perf_counter()
    run_ = AgentRun(id=uuid.uuid4(), agent="order", trigger=trigger or event_type, order_id=order.id,
                    shop_id=order.shop_id, input={"event": event}, status="running",
                    started_at=datetime.now(timezone.utc))
    session.add(run_)
    session.flush()
    events.publish_after_commit(session, "agent.run", {
        "run_id": str(run_.id), "shop_id": str(order.shop_id), "agent": "order", "trigger": run_.trigger,
        "order_code": order.code, "status": "running", "started_at": run_.started_at.isoformat()})
    session.commit()

    history: list[dict] = []
    modes: list[str] = []
    errors: list[str] = []
    final = None
    use_rules = False
    for turn in range(1, MAX_TURNS + 1):
        message = build_message(run_.id, event, history, turn)
        if use_rules:
            data, mode = fallback(message), "fallback"
        else:
            res = lyzr_client.chat("order", message, session_id=f"order-{run_.id}",
                                   user_id=f"sonasetu:{order.shop_id}", contract=OrderTurn, fallback=fallback,
                                   replay_input=replay_key(event, history, turn))
            data, mode = res.data, res.mode
            if res.error:
                errors.append(res.error)
            use_rules = mode == "fallback"          # once Lyzr fails, finish the run on rules (no half-plans)
        modes.append(mode)
        turn_ = OrderTurn.model_validate(data)
        if turn_.final is not None and not turn_.tool_calls:
            final = turn_.final.model_dump()
            break
        for c in turn_.tool_calls:
            args = {**c.args}
            if "order_code" in tools.TOOLS.get(c.tool, tools.TOOLS["get_order"]).args and not args.get("order_code"):
                args["order_code"] = order.code
            result = tools.call(session, run_.id, c.tool, args, mode=mode, shop_id=order.shop_id)
            history.append({"tool": c.tool, "args": args, "why": c.why, "result": result, "mode": mode})
        if turn_.final is not None:
            final = turn_.final.model_dump()
            break
    if final is None:
        final = {"summary": f"{order.code}: stopped after {MAX_TURNS} turns.", "actions": [],
                 "next_check_hours": 24, "needs_human": True}

    # Steps the process requires whatever the model decides (the M13 eval found the live agent sometimes ends a
    # return without putting the settlement up). Code completes them inside the same run, logged as a guard step,
    # and the eval counts how often it had to.
    filled = []
    for tool, extra in REQUIRED.get(event_type, []):
        if not any(h["tool"] == tool and h["result"].get("ok") for h in history):
            args = {"order_code": order.code, **extra}
            result = tools.call(session, run_.id, tool, args, mode=modes[-1] if modes else "fallback", shop_id=order.shop_id)
            history.append({"tool": tool, "args": args, "why": "required step the agent skipped (code guard)",
                            "result": result, "mode": "guard"})
            filled.append(tool)

    mode = "replay" if "replay" in modes else ("fallback" if "fallback" in modes else "live")
    run_ = session.get(AgentRun, run_.id)
    run_.output = {**final, "turns": len(modes), "modes": modes, "errors": errors[:3], "guard_filled": filled,
                   "calls": [{"tool": h["tool"], "why": h["why"], "ok": h["result"].get("ok")} for h in history]}
    run_.mode = mode
    run_.ok = all(h["result"].get("ok") for h in history)
    run_.status = "done"
    run_.finished_at = datetime.now(timezone.utc)
    run_.latency_ms = int((time.perf_counter() - t0) * 1000)
    events.publish_after_commit(session, "agent.run", {
        "run_id": str(run_.id), "shop_id": str(order.shop_id), "agent": "order", "trigger": run_.trigger,
        "order_code": order.code, "status": "done", "mode": mode, "ok": run_.ok, "summary": final["summary"],
        "latency_ms": run_.latency_ms, "turns": len(modes)})
    session.commit()
    return {"run_id": str(run_.id), "mode": mode, "ok": run_.ok, "final": final, "calls": history, "errors": errors}


def due_followups(session: Session, now: datetime | None = None) -> list[tuple[uuid.UUID, uuid.UUID]]:
    """Follow-ups whose time has come: mark them done and return (followup id, order id) to run."""
    from app.models import Followup
    now = now or datetime.now(timezone.utc)
    rows = list(session.scalars(select(Followup).where(Followup.done.is_(False), Followup.due_at <= now)
                                .with_for_update(skip_locked=True).limit(20)))
    for f in rows:
        f.done = True
    session.commit()
    return [(f.id, f.order_id) for f in rows if f.order_id]
