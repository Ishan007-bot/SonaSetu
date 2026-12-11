import uuid

from fastapi import APIRouter, Depends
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
