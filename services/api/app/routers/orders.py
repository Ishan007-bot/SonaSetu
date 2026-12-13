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

from app import events
from app.db import get_session
from app.domain import challan as challans
from app.domain import ledger, massbalance
from app.models import Challan, Karigar, LedgerEntry, Order, Photo, Shop, Terms
from app.schemas import (BalanceOut, ChallanBrief, IssueIn, IssueOut, LedgerEntryOut, OrderDetailOut, OrderIn,
                         OrderOut, OrderStatus, StatusIn, TermsOut)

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
        session.flush()
        events.publish_after_commit(session, "order.created", {"order_id": str(order.id), "code": order.code,
                                                               "shop_id": str(order.shop_id), "status": "draft"})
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
                          ledger_entry_count=len(entries),
                          karigar_confirmation=_karigar_confirmation(session, order))


def _karigar_confirmation(session: Session, order: Order) -> dict | None:
    """The karigar's answer to the gold issued on this order (M8): confirmed, disputed, or still waiting."""
    from app.models import Confirmation
    issue = session.scalar(select(LedgerEntry).where(LedgerEntry.order_id == order.id, LedgerEntry.kind == "ISSUE")
                           .order_by(LedgerEntry.seq.desc()).limit(1))
    if issue is None:
        return None
    c = session.scalar(select(Confirmation).where(Confirmation.ledger_entry_id == issue.id,
                                                  Confirmation.party == "karigar")
                       .order_by(Confirmation.at.desc()).limit(1))
    if c is None:
        return {"status": "waiting", "entry_seq": issue.seq, "at": None, "method": None}
    return {"status": c.status, "entry_seq": issue.seq, "at": c.at.isoformat() if c.at else None, "method": f"{'voice' if c.audio_path else 'text'} via {c.channel or 'sim'}"}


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
    events.publish_after_commit(session, "order.status", {"order_id": str(order.id), "code": order.code,
                                                          "shop_id": str(order.shop_id), "status": body.status})
    session.commit()
    return order


def _issue_out(order: Order, entry: LedgerEntry, flags: list[str], duplicate: bool, session: Session) -> IssueOut:
    c = session.scalar(select(Challan).where(Challan.ledger_entry_id == entry.id))
    return IssueOut(order_code=order.code, status=order.status,
                    entry=LedgerEntryOut.model_validate(entry), flags=flags, duplicate=duplicate,
                    challan=ChallanBrief(id=c.id, number=c.number, date=c.date, direction=c.direction) if c else None)


@router.post("/{code}/issue", response_model=IssueOut)
def issue_gold(code: str, body: IssueIn, session: Session = Depends(get_session)):
    """Seal an ISSUE into the shop's ledger (plan.md screen 2; M4).

    Idempotent on client_uuid: the phone may retry a sync any number of times and the entry is
    appended once. The QR token the phone saw is checked against the order's; a missing or wrong
    token and a typed weight that differs from the photo's reading are flagged, never blocked.
    """
    order = get_order_or_404(session, code)
    done = session.scalar(select(LedgerEntry).where(LedgerEntry.client_uuid == body.client_uuid))
    if done is not None:
        if done.order_id != order.id:
            raise HTTPException(status_code=409, detail="client_uuid already used for another order")
        return _issue_out(order, done, [], duplicate=True, session=session)
    if order.status != "draft":
        raise HTTPException(status_code=409, detail=f"order {code} is {order.status}; only a draft can be issued")

    flags: list[str] = []
    if body.qr_token_seen is None:
        flags.append("token_missing")
    elif body.qr_token_seen != order.qr_token:
        flags.append("token_mismatch")
    if body.photo_id is not None:
        photo = session.get(Photo, body.photo_id)
        if photo is None:
            raise HTTPException(status_code=422, detail="photo not found")
        photo.qr_token_seen = body.qr_token_seen
        if photo.final_reading_mg is not None and photo.final_reading_mg != body.gross_mg:
            flags.append("reading_differs")
            photo.manual_override = True
        photo.flags = sorted(set(photo.flags or []) | set(flags))
    else:
        flags.append("no_photo")

    try:
        entry = ledger.append(session, order.shop_id, kind="ISSUE", order_id=order.id,
                              gross_mg=body.gross_mg, purity_ppt=body.purity_ppt,
                              purity_status="declared", photo_id=body.photo_id,
                              client_created_at=body.client_created_at, client_uuid=body.client_uuid)
        order.status = "issued"
        events.publish_after_commit(session, "order.status", {"order_id": str(order.id), "code": order.code,
                                                              "shop_id": str(order.shop_id), "status": "issued"})
        challans.create_for_entry(session, entry)   # Rule 55 challan travels with the gold (build.md 5.6)
        session.commit()
    except IntegrityError:                      # the same client_uuid raced in on another request
        session.rollback()
        done = session.scalar(select(LedgerEntry).where(LedgerEntry.client_uuid == body.client_uuid))
        if done is None:
            raise
        return _issue_out(get_order_or_404(session, code), done, [], duplicate=True, session=session)
    session.refresh(order)
    return _issue_out(order, entry, flags, duplicate=False, session=session)
