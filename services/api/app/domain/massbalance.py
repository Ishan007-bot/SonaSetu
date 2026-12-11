"""Mass balance per order, in fine mg (build.md section 5.3, plan.md section 5).

issued = piece + scrap + recovered_share + unexplained
"""
from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import LedgerEntry


def balance(entries: Iterable) -> dict:
    entries = list(entries)
    s = lambda k: sum(e.fine_mg for e in entries if e.kind == k)  # noqa: E731
    issued, piece, scrap, rec = s("ISSUE"), s("RETURN_PIECE"), s("RETURN_SCRAP"), s("RECOVERY_ALLOC")
    loss = issued - piece - scrap
    return {"issued": issued, "piece": piece, "scrap": scrap, "recovered": rec,
            "observed_loss": loss, "unexplained": loss - rec,
            "wastage_ppt": round(1000 * loss / issued) if issued else 0,
            "unexplained_ppt": round(1000 * (loss - rec) / issued) if issued else 0}


def order_entries(session: Session, order_id) -> list[LedgerEntry]:
    stmt = (select(LedgerEntry).where(LedgerEntry.order_id == order_id)
            .order_by(LedgerEntry.shop_id, LedgerEntry.seq))
    return list(session.scalars(stmt))


def order_balance(session: Session, order_id) -> dict:
    return balance(order_entries(session, order_id))
