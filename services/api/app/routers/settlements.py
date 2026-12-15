"""Settlement and approvals (build.md 5.8; M11).

POST /api/orders/{code}/settlement        draft one (code computes, the Settlement Agent words it), ask the karigar
GET  /api/orders/{code}/settlement        the order's live settlement
GET  /api/settlements?shop_id=            a shop's settlements, newest first
GET  /api/settlements/{id}                one settlement with both approvals
POST /api/settlements/{id}/approve        the jeweller's decision in the app ({"decision": "approve"|"reject"})
POST /api/settlements/{id}/pay            body {utr?}: simulated reference without a UTR, the bank's UTR with one; 409 unless both approved
PUT  /api/karigars/{id}/upi               the karigar's UPI id, for the payment link and QR
The karigar approves by voice (app/channels/karigar.py). Agents have no route to approve or pay.
"""
from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_session
from app.domain import settlement as st
from app.models import Karigar, Settlement
from app.routers.orders import get_order_or_404

router = APIRouter(prefix="/api", tags=["settlements"])


def _get(session: Session, sid: uuid.UUID) -> Settlement:
    s = session.get(Settlement, sid)
    if s is None:
        raise HTTPException(404, "settlement not found")
    return s


@router.post("/orders/{code}/settlement", status_code=201)
async def draft(code: str, session: Session = Depends(get_session)) -> dict:
    order = get_order_or_404(session, code)
    try:
        s = await run_in_threadpool(lambda: st.propose(session, order, drafted_by="jeweller"))
    except st.Blocked as e:
        raise HTTPException(409, str(e)) from e
    except IntegrityError:                     # a double tap raced: return the one that won
        session.rollback()
        s = st.current(session, order)
    return st.view(session, s)


@router.get("/orders/{code}/settlement")
def for_order(code: str, session: Session = Depends(get_session)) -> dict:
    s = st.current(session, get_order_or_404(session, code))
    if s is None:
        raise HTTPException(404, "no settlement for this order yet")
    return st.view(session, s)


@router.get("/settlements")
def listing(shop_id: uuid.UUID | None = None, session: Session = Depends(get_session)) -> list[dict]:
    q = select(Settlement).order_by(Settlement.created_at.desc()).limit(50)
    if shop_id:
        q = q.where(Settlement.shop_id == shop_id)
    return [st.view(session, s) for s in session.scalars(q)]


@router.get("/settlements/{sid}")
def one(sid: uuid.UUID, session: Session = Depends(get_session)) -> dict:
    return st.view(session, _get(session, sid))


class PayIn(BaseModel):
    utr: str | None = None


class DecisionIn(BaseModel):
    decision: Literal["approve", "reject"]


@router.post("/settlements/{sid}/approve")
def approve(sid: uuid.UUID, body: DecisionIn, session: Session = Depends(get_session)) -> dict:
    s = _get(session, sid)
    try:
        st.decide(session, s, party="jeweller", decision=body.decision, channel="app")
    except st.Blocked as e:
        raise HTTPException(409, str(e)) from e
    return st.view(session, s)


@router.post("/settlements/{sid}/pay")
def pay(sid: uuid.UUID, body: PayIn | None = None, session: Session = Depends(get_session)) -> dict:
    s = _get(session, sid)
    try:
        st.pay(session, s, utr=body.utr if body else None)
    except st.Blocked as e:
        raise HTTPException(409, str(e)) from e
    return st.view(session, s)


class UpiIn(BaseModel):
    upi_id: str


@router.put("/karigars/{kid}/upi")
def set_upi(kid: uuid.UUID, body: UpiIn, session: Session = Depends(get_session)) -> dict:
    k = session.get(Karigar, kid)
    if k is None:
        raise HTTPException(404, "karigar not found")
    v = body.upi_id.strip()
    if not st.valid_vpa(v):
        raise HTTPException(422, "a UPI id looks like name@bank")
    k.upi_id = v
    session.commit()
    return {"karigar_id": str(k.id), "upi_id": k.upi_id}
