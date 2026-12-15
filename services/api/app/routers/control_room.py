"""Control Room (build.md 8; M1 tamper/restore, M7 snapshot, live stream and demo-safe mode switch).

Both endpoints need the X-Admin-Key header and are disabled when ADMIN_KEY is empty.
They lift the append-only rule for one UPDATE inside a transaction, then put it back.
"""
import asyncio
import json
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app import events
from app.agents import registry, replay
from app.config import settings
from app.db import get_session
from app.domain import ledger, massbalance
from app.domain.units import fine_mg
from app.models import (AgentRun, AgentStep, Followup, Handoff, Karigar, LedgerEntry, Message, Order, Proposal,
                        Shop, User)
from app.schemas import RestoreIn, TamperIn, TamperOut

router = APIRouter(prefix="/api/control-room", tags=["control-room"])


def require_admin(x_admin_key: str = Header(default="")) -> None:
    if not settings.ADMIN_KEY or not secrets.compare_digest(x_admin_key, settings.ADMIN_KEY):
        raise HTTPException(status_code=403, detail="admin key required")


def _get_entry(session: Session, shop_id, seq) -> LedgerEntry:
    row = session.scalar(select(LedgerEntry).where(LedgerEntry.shop_id == shop_id,
                                                   LedgerEntry.seq == seq))
    if row is None:
        raise HTTPException(status_code=404, detail="ledger entry not found")
    return row


def _force_set_gross(session: Session, entry_id: int, gross_mg: int) -> None:
    session.execute(text("DROP RULE no_update ON ledger_entries"))
    session.execute(text("UPDATE ledger_entries SET gross_mg = :g WHERE id = :i"),
                    {"g": gross_mg, "i": entry_id})
    session.execute(text(
        "CREATE RULE no_update AS ON UPDATE TO ledger_entries DO INSTEAD NOTHING"))
    session.commit()
    session.expire_all()


@router.post("/tamper", response_model=TamperOut, dependencies=[Depends(require_admin)])
def tamper(body: TamperIn, session: Session = Depends(get_session)):
    row = _get_entry(session, body.shop_id, body.seq)
    before = row.gross_mg
    after = max(0, before + body.delta_mg)
    _force_set_gross(session, row.id, after)
    out = TamperOut(seq=body.seq, gross_mg_before=before, gross_mg_after=after,
                    verify=ledger.verify(session, body.shop_id))
    events.publish("chain.tampered", {"shop_id": str(body.shop_id), "seq": body.seq, "gross_mg": after,
                                      "verify": out.verify.model_dump(mode="json")})
    return out


@router.post("/restore", response_model=TamperOut, dependencies=[Depends(require_admin)])
def restore(body: RestoreIn, session: Session = Depends(get_session)):
    """Find the original gross weight from the stored hash, so no state is kept between calls."""
    row = _get_entry(session, body.shop_id, body.seq)
    before = row.gross_mg
    approx = row.fine_mg * 1000 // row.purity_ppt
    spread = 1000 // row.purity_ppt + 2      # every gross value that rounds to this fine value
    for candidate in range(max(0, approx - spread), approx + spread + 1):
        if fine_mg(candidate, row.purity_ppt) != row.fine_mg:
            continue
        if ledger.compute_hash(row.prev_hash, {**row.as_dict(), "gross_mg": candidate}) == row.hash:
            if candidate != before:
                _force_set_gross(session, row.id, candidate)
            out = TamperOut(seq=body.seq, gross_mg_before=before, gross_mg_after=candidate,
                            verify=ledger.verify(session, body.shop_id))
            events.publish("chain.restored", {"shop_id": str(body.shop_id), "seq": body.seq, "gross_mg": candidate,
                                              "verify": out.verify.model_dump(mode="json")})
            return out
    raise HTTPException(status_code=409, detail="original value not recoverable from hash")


# ---------------------------------------------------------------- M7: what the jury screen shows
MODES = ("auto", "fallback", "replay", "off")
STREAM_TOPICS = {"agent.run", "agent.step", "ledger.committed", "order.status", "order.created", "message.queued",
                 "chain.tampered", "chain.restored", "mode.changed", "voice.received", "confirmation.recorded",
                 "message.delivered"}
OPEN = ("issued", "in_progress")


def _g(mg: int) -> float:
    return round(mg / 1000, 3)


def _run_out(r: AgentRun, steps: list[AgentStep], code: str | None) -> dict:
    return {"run_id": str(r.id), "agent": r.agent, "trigger": r.trigger, "order_code": code, "mode": r.mode,
            "status": r.status or "done", "ok": r.ok, "latency_ms": r.latency_ms,
            "started_at": r.started_at.isoformat() if r.started_at else None,
            "summary": (r.output or {}).get("summary") or _voice_summary(r.output),
            "steps": [{"step_id": s.id, "tool": s.tool, "args": s.args, "result": s.result, "mode": s.mode,
                       "ok": s.ok if s.ok is not None else True, "at": s.at.isoformat() if s.at else None}
                      for s in steps]}


def _voice_summary(out: dict | None) -> str | None:
    if not out or "intent" not in out:
        return None
    w = f" {out['weight_g']:.3f} g" if out.get("weight_g") is not None else ""
    return f"{out['intent']}{w}: {out.get('reply_text', '')}"


def kpis(session: Session, shop_id: uuid.UUID) -> dict:
    orders = list(session.scalars(select(Order).where(Order.shop_id == shop_id)))
    gold_out, unexplained, returned = 0, 0, 0
    month = datetime.now(timezone.utc).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    for o in orders:
        es = massbalance.order_entries(session, o.id)
        b = massbalance.balance(es)
        if o.status in OPEN:
            gold_out += b["issued"] - b["piece"] - b["scrap"]
        if any(e.kind == "RETURN_PIECE" and e.created_at and e.created_at >= month for e in es):
            unexplained += b["unexplained"]
            returned += 1
    since = datetime.now(timezone.utc) - timedelta(days=30)
    disputes = session.scalar(select(func.count()).select_from(AgentRun).where(
        AgentRun.shop_id == shop_id, AgentRun.agent == "voice_intent", AgentRun.started_at >= since,
        AgentRun.output["intent"].astext == "dispute_weight")) or 0
    handoffs = session.scalar(select(func.count()).select_from(Handoff).where(
        Handoff.shop_id == shop_id, Handoff.status == "open")) or 0
    return {"gold_out_fine_g": _g(gold_out), "unexplained_loss_month_g": _g(unexplained),
            "orders_returned_month": returned,
            "median_days_to_payment": None,          # settlements and payments arrive in M11
            "open_disputes": disputes + handoffs}


@router.get("/snapshot")
def snapshot(shop_id: uuid.UUID, session: Session = Depends(get_session)):
    """Everything the Control Room draws on first load; the stream keeps it current."""
    if session.get(Shop, shop_id) is None:
        raise HTTPException(status_code=404, detail="shop not found")
    codes = dict(session.execute(select(Order.id, Order.code).where(Order.shop_id == shop_id)).all())
    runs = list(session.scalars(select(AgentRun).where(AgentRun.shop_id == shop_id, AgentRun.agent != "compliance")
                                .order_by(AgentRun.started_at.desc()).limit(15)))
    steps: dict = {}
    if runs:
        for st in session.scalars(select(AgentStep).where(AgentStep.run_id.in_([r.id for r in runs]))
                                  .order_by(AgentStep.id)):
            steps.setdefault(st.run_id, []).append(st)
    names = dict(session.execute(select(Karigar.id, User.name).join(User, User.id == Karigar.user_id)).all())
    orders = list(session.scalars(select(Order).where(Order.shop_id == shop_id).order_by(Order.code)))
    chain = list(session.scalars(select(LedgerEntry).where(LedgerEntry.shop_id == shop_id)
                                 .order_by(LedgerEntry.seq.desc()).limit(10)))
    msgs = list(session.scalars(select(Message).where(Message.shop_id == shop_id)
                                .order_by(Message.created_at.desc()).limit(8)))
    order_codes = {o.id: o.code for o in orders}
    pending_followups = session.scalar(select(func.count()).select_from(Followup).where(
        Followup.order_id.in_(list(codes)), Followup.done.is_(False))) if codes else 0
    return {
        "shop_id": str(shop_id),
        "mode": (settings.DEMO_SAFE_MODE or "auto").lower(),
        "lyzr": {"key": bool(settings.LYZR_API_KEY.strip()), "agents": registry.configured(),
                 "replay_recorded": {"order": replay.size("order"), "voice_intent": replay.size("voice_intent")}},
        "kpis": kpis(session, shop_id),
        "runs": [_run_out(r, steps.get(r.id, []), codes.get(r.order_id)) for r in runs],
        "orders": [{"code": o.code, "status": o.status, "process": o.process, "design": o.design,
                    "karigar": names.get(o.karigar_id), "due_date": o.due_date.isoformat() if o.due_date else None}
                   for o in orders],
        "chain": [{"seq": e.seq, "kind": e.kind, "gross_g": _g(e.gross_mg), "fine_g": _g(e.fine_mg),
                   "order_code": order_codes.get(e.order_id), "hash": e.hash, "prev_hash": e.prev_hash}
                  for e in reversed(chain)],
        "verify": ledger.verify(session, shop_id),
        "messages": [{"id": str(m.id), "order_code": order_codes.get(m.order_id), "to": m.to_party,
                      "language": m.language, "template": m.template, "text": m.text, "voice": m.voice,
                      "created_at": m.created_at.isoformat() if m.created_at else None} for m in msgs],
        "pending": {"followups": pending_followups or 0,
                    "proposals": session.scalar(select(func.count()).select_from(Proposal).where(
                        Proposal.shop_id == shop_id, Proposal.status == "pending")) or 0},
    }


@router.get("/runs/{run_id}")
def run_detail(run_id: uuid.UUID, session: Session = Depends(get_session)):
    r = session.get(AgentRun, run_id)
    if r is None:
        raise HTTPException(status_code=404, detail="run not found")
    steps = list(session.scalars(select(AgentStep).where(AgentStep.run_id == r.id).order_by(AgentStep.id)))
    code = session.scalar(select(Order.code).where(Order.id == r.order_id)) if r.order_id else None
    return {**_run_out(r, steps, code), "input": r.input, "output": r.output}


@router.get("/stream")
async def stream(shop_id: uuid.UUID, request: Request):
    """Server-Sent Events for one shop (build.md 8: live updates)."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue(maxsize=1000)
    shop = str(shop_id)

    def put(item) -> None:
        if not queue.full():
            queue.put_nowait(item)

    def handler(topic: str, payload) -> None:
        if topic not in STREAM_TOPICS or not isinstance(payload, dict):
            return
        if payload.get("shop_id") not in (shop, None):
            return
        loop.call_soon_threadsafe(put, (topic, payload))

    async def gen():
        events.subscribe("*", handler)
        try:
            yield "retry: 3000\n\n"
            yield f"event: hello\ndata: {json.dumps({'shop_id': shop})}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    topic, payload = await asyncio.wait_for(queue.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
                    continue
                yield f"event: {topic}\ndata: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"
        finally:
            events.unsubscribe("*", handler)

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


class ModeIn(BaseModel):
    mode: str


@router.get("/mode")
def get_mode():
    return {"mode": (settings.DEMO_SAFE_MODE or "auto").lower(), "modes": MODES}


@router.post("/mode", dependencies=[Depends(require_admin)])
def set_mode(body: ModeIn):
    """Demo-safe toggle (build.md 12): auto = live with fallback, replay = recorded answers only,
    fallback = rules only, no Lyzr call (venue network down, nothing recorded); off = live without recording. Lasts until the API restarts; .env sets the start value."""
    mode = body.mode.lower()
    if mode not in MODES:
        raise HTTPException(status_code=422, detail=f"mode must be one of {', '.join(MODES)}")
    settings.DEMO_SAFE_MODE = mode
    events.publish("mode.changed", {"shop_id": None, "mode": mode})
    return {"mode": mode}


@router.get("/metrics")
def metrics() -> dict:
    """The plan.md 9 table, built from ml/eval/results.json by ml/eval/metrics_table.py (no number typed by hand)."""
    from ml.eval import metrics_table
    m = metrics_table.load()
    return {"rows": m["rows"], "agent": m["raw"].get("agent", {}), "voice_sets": len(m["raw"].get("voice", {})),
            "source": "ml/eval/results.json"}
