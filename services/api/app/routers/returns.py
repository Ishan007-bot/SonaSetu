"""Receive a return, judge its wastage, explain it, and show an order's life (plan.md screen 4; build.md 5.3, 5.5; M9).

POST /api/orders/{code}/return       piece (and scrap) weighed back in -> RETURN_SCRAP, RETURN_PIECE, challan "back"
GET  /api/orders/{code}/wastage      balance, usual range, flags and the Wastage Explainer's words (?lang=, ?fresh=)
GET  /api/orders/{code}/timeline     every event on the order: ledger, challans, karigar messages and answers, agents
"""
from __future__ import annotations

import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import events
from app.agents import wastage_explainer
from app.db import get_session
from app.domain import challan as challans
from app.domain import ledger, wastage
from app.models import AgentRun, Challan, Confirmation, LedgerEntry, Message, Order, Photo
from app.routers.orders import get_order_or_404
from app.schemas import ChallanBrief, LedgerEntryOut

router = APIRouter(prefix="/api/orders", tags=["returns"])
SCRAP_NS = uuid.UUID("5c8a7c3e-0d1b-4b7e-9a51-6f0e3c2a9b10")


class Weighed(BaseModel):
    gross_mg: int = Field(gt=0, le=10_000_000)
    purity_ppt: int = Field(ge=1, le=999, examples=[916])
    photo_id: uuid.UUID | None = None


class ReturnIn(BaseModel):
    """The finished piece (and any scrap) weighed back in, possibly offline and synced later."""
    client_uuid: uuid.UUID = Field(description="Made on the phone; a retried sync sends the same one")
    client_created_at: datetime
    piece: Weighed
    scrap: Weighed | None = None
    qr_token_seen: str | None = Field(default=None, max_length=64)


class ReturnOut(BaseModel):
    order_code: str
    status: str
    entries: list[LedgerEntryOut]
    flags: list[str]
    duplicate: bool
    challan: ChallanBrief | None = None
    assessment: dict


def _photo_flags(session: Session, w: Weighed, token: str | None) -> list[str]:
    if w.photo_id is None:
        return ["no_photo"]
    photo = session.get(Photo, w.photo_id)
    if photo is None:
        raise HTTPException(422, "photo not found")
    photo.qr_token_seen = token
    if photo.final_reading_mg is not None and photo.final_reading_mg != w.gross_mg:
        photo.manual_override = True
        return ["reading_differs"]
    return []


def _out(session: Session, order: Order, piece: LedgerEntry, flags: list[str], duplicate: bool) -> ReturnOut:
    entries = list(session.scalars(select(LedgerEntry).where(
        LedgerEntry.order_id == order.id, LedgerEntry.kind.in_(("RETURN_PIECE", "RETURN_SCRAP")),
        LedgerEntry.client_uuid.in_((piece.client_uuid, uuid.uuid5(SCRAP_NS, str(piece.client_uuid)))))
        .order_by(LedgerEntry.seq)))
    c = session.scalar(select(Challan).where(Challan.ledger_entry_id == piece.id))
    return ReturnOut(order_code=order.code, status=order.status, flags=flags, duplicate=duplicate,
                     entries=[LedgerEntryOut.model_validate(e) for e in entries],
                     challan=ChallanBrief(id=c.id, number=c.number, date=c.date, direction=c.direction) if c else None,
                     assessment=wastage.assess(session, order))


@router.post("/{code}/return", response_model=ReturnOut)
def receive_return(code: str, body: ReturnIn, session: Session = Depends(get_session)):
    """Seal a return into the ledger. Idempotent on client_uuid. Scrap is sealed first so it travels on the
    piece's return challan. A return heavier than the gold issued is flagged, never blocked (solder, findings)."""
    order = get_order_or_404(session, code)
    done = session.scalar(select(LedgerEntry).where(LedgerEntry.client_uuid == body.client_uuid))
    if done is not None:
        if done.order_id != order.id:
            raise HTTPException(409, "client_uuid already used for another order")
        return _out(session, order, done, [], duplicate=True)
    if order.status not in ("issued", "in_progress", "disputed"):
        raise HTTPException(409, f"order {code} is {order.status}; only gold that is out can come back")

    flags: list[str] = []
    if body.qr_token_seen is None:
        flags.append("token_missing")
    elif body.qr_token_seen != order.qr_token:
        flags.append("token_mismatch")
    flags += _photo_flags(session, body.piece, body.qr_token_seen)
    if body.scrap is not None:
        flags += [f"scrap_{f}" for f in _photo_flags(session, body.scrap, body.qr_token_seen) if f != "no_photo"]
    try:
        if body.scrap is not None:
            ledger.append(session, order.shop_id, kind="RETURN_SCRAP", order_id=order.id,
                          gross_mg=body.scrap.gross_mg, purity_ppt=body.scrap.purity_ppt, photo_id=body.scrap.photo_id,
                          client_created_at=body.client_created_at,
                          client_uuid=uuid.uuid5(SCRAP_NS, str(body.client_uuid)))
        piece = ledger.append(session, order.shop_id, kind="RETURN_PIECE", order_id=order.id,
                              gross_mg=body.piece.gross_mg, purity_ppt=body.piece.purity_ppt,
                              photo_id=body.piece.photo_id, client_created_at=body.client_created_at,
                              client_uuid=body.client_uuid)
        session.flush()
        issued = sum(e.fine_mg for e in session.scalars(select(LedgerEntry).where(
            LedgerEntry.order_id == order.id, LedgerEntry.kind == "ISSUE")))
        back = sum(e.fine_mg for e in session.scalars(select(LedgerEntry).where(
            LedgerEntry.order_id == order.id, LedgerEntry.kind.in_(("RETURN_PIECE", "RETURN_SCRAP")))))
        if back > issued:
            flags.append("returned_more_than_issued")
        order.status = "returned"
        events.publish_after_commit(session, "order.status", {"order_id": str(order.id), "code": order.code,
                                                              "shop_id": str(order.shop_id), "status": "returned"})
        challans.create_for_entry(session, piece)          # Rule 55 challan for the article coming back
        session.commit()
    except IntegrityError:
        session.rollback()
        done = session.scalar(select(LedgerEntry).where(LedgerEntry.client_uuid == body.client_uuid))
        if done is None:
            raise
        return _out(session, get_order_or_404(session, code), done, [], duplicate=True)
    session.refresh(order)
    return _out(session, order, piece, flags, duplicate=False)


@router.get("/{code}/wastage")
async def order_wastage(code: str, lang: str | None = Query(None, pattern="^(en|hi|bn|kn)$"), fresh: bool = False,
                        explain: bool = True, session: Session = Depends(get_session)) -> dict:
    """Balance, usual range and flags, plus the Wastage Explainer's words. explain=false skips the agent: the
    live preview while weighing and the gauge use it, so they are instant and spend no Lyzr credits."""
    order = get_order_or_404(session, code)
    if not explain:
        return {"order_code": order.code, "assessment": wastage.assess(session, order)}
    return await run_in_threadpool(lambda: wastage_explainer.explain(session, order, lang, trigger="screen",
                                                                     fresh=fresh))


@router.get("/{code}/timeline")
def order_timeline(code: str, session: Session = Depends(get_session)) -> dict:
    """The order's story in time order, for the order card (build.md 8: timeline, balance bar, agent notes)."""
    order = get_order_or_404(session, code)
    items: list[dict] = [{"at": order.created_at, "kind": "created", "title": "Order created",
                          "detail": f"{order.process}{' · ' + order.design if order.design else ''}"}]
    entries = list(session.scalars(select(LedgerEntry).where(LedgerEntry.order_id == order.id)
                                   .order_by(LedgerEntry.seq)))
    label = {"ISSUE": "Gold issued", "RETURN_PIECE": "Piece returned", "RETURN_SCRAP": "Scrap returned",
             "RECOVERY_ALLOC": "Recovered by the refiner", "ADJUSTMENT": "Adjustment"}
    for e in entries:
        items.append({"at": e.client_created_at or e.created_at, "kind": e.kind.lower(), "title": label[e.kind],
                      "detail": f"{e.gross_mg / 1000:.3f} g at {e.purity_ppt} = {e.fine_mg / 1000:.3f} g fine",
                      "seq": e.seq, "hash": e.hash[:12]})
    ids = [e.id for e in entries]
    if ids:
        for c in session.scalars(select(Challan).where(Challan.ledger_entry_id.in_(ids))):
            items.append({"at": next(e.client_created_at or e.created_at for e in entries if e.id == c.ledger_entry_id),
                          "kind": "challan", "title": f"Challan {c.number}", "detail": f"GST delivery challan ({c.direction})",
                          "challan_id": str(c.id)})
        for cf in session.scalars(select(Confirmation).where(Confirmation.ledger_entry_id.in_(ids))):
            items.append({"at": cf.at, "kind": f"karigar_{cf.status}",
                          "title": "Karigar confirmed the weight" if cf.status == "confirmed"
                          else "Karigar says the weight is different",
                          "detail": cf.transcript, "language": cf.language})
    for m in session.scalars(select(Message).where(Message.order_id == order.id).order_by(Message.created_at)):
        if m.direction == "in":
            continue                                         # the karigar's answers show as confirmations
        items.append({"at": m.created_at, "kind": f"message_{m.to_party}",
                      "title": "Message to the karigar" if m.to_party == "karigar" else "Note to the jeweller",
                      "detail": m.text, "language": m.language, "voice": bool(m.voice)})
    for r in session.scalars(select(AgentRun).where(AgentRun.order_id == order.id, AgentRun.agent != "voice_intent")
                             .order_by(AgentRun.started_at)):
        if r.status != "done" or not r.output:
            continue
        if r.agent == "wastage_explainer":
            items.append({"at": r.started_at, "kind": "agent_wastage", "title": "Wastage explained",
                          "detail": r.output.get("explanation"), "mode": r.mode, "language": (r.input or {}).get("language")})
        elif r.agent == "order":
            items.append({"at": r.started_at, "kind": "agent_order", "title": "Order Agent",
                          "detail": (r.output or {}).get("summary"), "mode": r.mode})
    from app.models import Approval, Settlement
    for st_ in session.scalars(select(Settlement).where(Settlement.order_id == order.id)):
        rs = f"₹{st_.total_paise / 100:,.2f}"
        items.append({"at": st_.created_at, "kind": "settlement", "title": "Settlement drafted",
                      "detail": f"{rs} (labour + GST), waiting for both approvals", "settlement_id": str(st_.id)})
        for a in session.scalars(select(Approval).where(Approval.subject_type == "settlement",
                                                        Approval.subject_id == st_.id)):
            items.append({"at": a.at, "kind": f"approval_{a.decision}",
                          "title": f"{a.party.capitalize()} {'approved' if a.decision == 'approve' else 'did not approve'}",
                          "detail": (a.evidence or {}).get("transcript") or f"in the {a.channel}",
                          "settlement_id": str(st_.id)})
        if st_.paid_at:
            items.append({"at": st_.paid_at, "kind": "settlement_paid", "title": "Paid (simulated UPI)",
                          "detail": f"{rs} · {st_.upi_ref}", "settlement_id": str(st_.id)})
    items = [i for i in items if i["at"] is not None]
    items.sort(key=lambda i: i["at"])
    for i in items:
        i["at"] = i["at"].isoformat()
    return {"order_code": order.code, "status": order.status, "items": items}
