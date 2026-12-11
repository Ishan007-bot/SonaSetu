"""Orders: create, list, detail with terms and mass balance, status changes.

Lifecycle (plan.md section 3): draft -> issued -> in_progress -> returned -> reconciled -> settled,
with disputed and cancelled as side states.
"""
import re
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db import get_session
from app.domain import massbalance
from app.models import Karigar, Order, Shop, Terms
from app.schemas import (BalanceOut, OrderDetailOut, OrderIn, OrderOut, OrderStatus, StatusIn,
                         TermsOut)

router = APIRouter(prefix="/api/orders", tags=["orders"])

TRANSITIONS: dict[str, set[str]] = {
    "draft": {"issued", "cancelled"},
    "issued": {"in_progress", "returned", "disputed", "cancelled"},
    "in_progress": {"returned", "disputed"},
    "returned": {"reconciled", "disputed"},
    "reconciled": {"settled", "disputed"},
    "disputed": {"in_progress", "returned", "reconciled", "cancelled"},
    "settled": set(),
    "cancelled": set(),
}
AUTO_PREFIX, AUTO_START = "A", 1001


def _next_code(session: Session) -> str:
    codes = session.scalars(select(Order.code).where(Order.code.like(f"{AUTO_PREFIX}-%")))
    nums = [int(m.group(1)) for c in codes if (m := re.fullmatch(rf"{AUTO_PREFIX}-(\d+)", c or ""))]
    return f"{AUTO_PREFIX}-{max(nums) + 1 if nums else AUTO_START}"


def get_order_or_404(session: Session, code: str) -> Order:
    order = session.scalar(select(Order).where(Order.code == code))
    if order is None:
        raise HTTPException(status_code=404, detail=f"order {code} not found")
    return order


def terms_for(session: Session, order: Order) -> Terms | None:
    return session.scalar(select(Terms).where(Terms.shop_id == order.shop_id,
                                              Terms.karigar_id == order.karigar_id,
                                              Terms.process == order.process))


@router.post("", response_model=OrderOut, status_code=201)
def create_order(body: OrderIn, session: Session = Depends(get_session)):
    if session.get(Shop, body.shop_id) is None:
        raise HTTPException(status_code=422, detail="shop not found")
    if session.get(Karigar, body.karigar_id) is None:
        raise HTTPException(status_code=422, detail="karigar not found")
    order = Order(**body.model_dump(exclude={"code"}), code=body.code or _next_code(session),
                  status="draft", qr_token=secrets.token_urlsafe(12))
    session.add(order)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail=f"order code {order.code} already exists")
    session.refresh(order)
    return order


@router.get("", response_model=list[OrderOut])
def list_orders(shop_id: str | None = None, karigar_id: str | None = None,
                status: OrderStatus | None = None, limit: int = Query(100, ge=1, le=500),
                session: Session = Depends(get_session)):
    stmt = select(Order).order_by(Order.created_at.desc(), Order.code).limit(limit)
    if shop_id:
        stmt = stmt.where(Order.shop_id == shop_id)
    if karigar_id:
        stmt = stmt.where(Order.karigar_id == karigar_id)
    if status:
        stmt = stmt.where(Order.status == status)
    return list(session.scalars(stmt))


@router.get("/{code}", response_model=OrderDetailOut)
def order_detail(code: str, session: Session = Depends(get_session)):
    order = get_order_or_404(session, code)
    entries = massbalance.order_entries(session, order.id)
    terms = terms_for(session, order)
    return OrderDetailOut(**OrderOut.model_validate(order).model_dump(),
                          terms=TermsOut.model_validate(terms) if terms else None,
                          balance=massbalance.balance(entries),
                          ledger_entry_count=len(entries))


@router.get("/{code}/balance", response_model=BalanceOut)
def order_balance(code: str, session: Session = Depends(get_session)):
    return massbalance.order_balance(session, get_order_or_404(session, code).id)


@router.post("/{code}/status", response_model=OrderOut)
def change_status(code: str, body: StatusIn, session: Session = Depends(get_session)):
    order = get_order_or_404(session, code)
    if body.status not in TRANSITIONS[order.status]:
        allowed = sorted(TRANSITIONS[order.status]) or ["none"]
        raise HTTPException(status_code=409,
                            detail=f"cannot go from {order.status} to {body.status}; "
                                   f"allowed: {', '.join(allowed)}")
    order.status = body.status
    session.commit()
    return order
