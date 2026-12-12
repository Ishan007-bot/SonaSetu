"""Shops and karigars for the app shell and the jeweller home (plan.md screen 1; M4)."""
import uuid
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import get_session
from app.domain import massbalance
from app.models import Karigar, LedgerEntry, Order, Shop, Terms, User
from app.schemas import KarigarOut, ShopOut, ShopSummaryOut

router = APIRouter(prefix="/api", tags=["shops"])
OPEN = ("issued", "in_progress")


@router.get("/shops", response_model=list[ShopOut])
def list_shops(session: Session = Depends(get_session)):
    return list(session.scalars(select(Shop).order_by(Shop.name)))


@router.get("/shops/{shop_id}/karigars", response_model=list[KarigarOut])
def shop_karigars(shop_id: uuid.UUID, session: Session = Depends(get_session)):
    """Karigars who have agreed terms or orders with this shop."""
    linked = select(Terms.karigar_id).where(Terms.shop_id == shop_id).union(
        select(Order.karigar_id).where(Order.shop_id == shop_id))
    rows = session.execute(
        select(Karigar, User.name).join(User, User.id == Karigar.user_id, isouter=True)
        .where(Karigar.id.in_(linked)).order_by(User.name))
    return [KarigarOut(id=k.id, name=name, languages=k.languages, skills=k.skills,
                       workshop_address=k.workshop_address, synthetic=k.synthetic)
            for k, name in rows]


@router.get("/shops/{shop_id}/summary", response_model=ShopSummaryOut)
def shop_summary(shop_id: uuid.UUID, session: Session = Depends(get_session)):
    if session.get(Shop, shop_id) is None:
        raise HTTPException(status_code=404, detail="shop not found")
    orders = list(session.scalars(select(Order).where(Order.shop_id == shop_id)))
    by_status: dict[str, int] = {}
    for o in orders:
        by_status[o.status] = by_status.get(o.status, 0) + 1
    gold_out = 0
    for o in orders:
        if o.status in OPEN:
            b = massbalance.order_balance(session, o.id)
            gold_out += b["issued"] - b["piece"] - b["scrap"]
    soon = date.today() + timedelta(days=2)
    due = sorted(o.code for o in orders
                 if o.status in ("draft",) + OPEN and o.due_date is not None and o.due_date <= soon)
    n = session.scalar(select(func.count()).select_from(LedgerEntry).where(LedgerEntry.shop_id == shop_id))
    return ShopSummaryOut(shop_id=shop_id, gold_out_fine_mg=gold_out, orders_by_status=by_status,
                          due_soon=due, ledger_entries=n or 0)
