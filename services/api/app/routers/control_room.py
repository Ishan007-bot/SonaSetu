"""Control Room. M1 has only the demo-only tamper/restore (build.md section 5.2).

Both endpoints need the X-Admin-Key header and are disabled when ADMIN_KEY is empty.
They lift the append-only rule for one UPDATE inside a transaction, then put it back.
"""
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_session
from app.domain import ledger
from app.domain.units import fine_mg
from app.models import LedgerEntry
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
    return TamperOut(seq=body.seq, gross_mg_before=before, gross_mg_after=after,
                     verify=ledger.verify(session, body.shop_id))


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
            return TamperOut(seq=body.seq, gross_mg_before=before, gross_mg_after=candidate,
                             verify=ledger.verify(session, body.shop_id))
    raise HTTPException(status_code=409, detail="original value not recoverable from hash")
