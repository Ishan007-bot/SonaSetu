import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_session
from app.domain import ledger
from app.schemas import LedgerEntryOut, VerifyOut

router = APIRouter(prefix="/api/ledger", tags=["ledger"])


@router.get("/{shop_id}/entries", response_model=list[LedgerEntryOut])
def list_entries(shop_id: uuid.UUID, session: Session = Depends(get_session)):
    return ledger.entries(session, shop_id)


@router.get("/{shop_id}/verify", response_model=VerifyOut)
def verify_chain(shop_id: uuid.UUID, session: Session = Depends(get_session)):
    return ledger.verify(session, shop_id)


@router.get("/{shop_id}/entries/{seq}")
def entry_proof(shop_id: uuid.UUID, seq: int, hash: str | None = None, session: Session = Depends(get_session)):
    """What the QR on a challan opens: the entry, whether the hash on the paper matches it, and
    whether the shop's chain verifies (build.md 5.6)."""
    found = next((e for e in ledger.entries(session, shop_id) if e.seq == seq), None)
    if found is None:
        raise HTTPException(status_code=404, detail="no such entry")
    chain = ledger.verify(session, shop_id)
    return {"entry": LedgerEntryOut.model_validate(found).model_dump(mode="json"),
            "hash_matches": None if hash is None else hash == found.hash,
            "chain": chain}
