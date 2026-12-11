"""Agreed terms per shop-karigar-process (plan.md section 5).

Wastage allowance, labour rate and who keeps the sweepings. SonaSetu records these;
it never decides them.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.models import Karigar, Shop, Terms
from app.schemas import Process, TermsIn, TermsOut

router = APIRouter(prefix="/api/terms", tags=["terms"])


@router.put("", response_model=TermsOut)
def upsert_terms(body: TermsIn, session: Session = Depends(get_session)):
    """Create or replace the terms for one shop + karigar + process."""
    if session.get(Shop, body.shop_id) is None:
        raise HTTPException(status_code=422, detail="shop not found")
    if session.get(Karigar, body.karigar_id) is None:
        raise HTTPException(status_code=422, detail="karigar not found")
    row = session.scalar(select(Terms).where(Terms.shop_id == body.shop_id,
                                             Terms.karigar_id == body.karigar_id,
                                             Terms.process == body.process))
    data = body.model_dump()
    data["agreed_at"] = data["agreed_at"] or datetime.now(timezone.utc)
    if row is None:
        row = Terms(**data)
        session.add(row)
    else:
        for k, v in data.items():
            setattr(row, k, v)
    session.commit()
    session.refresh(row)
    return row


@router.get("", response_model=list[TermsOut])
def list_terms(shop_id: str | None = None, karigar_id: str | None = None,
               process: Process | None = None, session: Session = Depends(get_session)):
    stmt = select(Terms).order_by(Terms.process)
    if shop_id:
        stmt = stmt.where(Terms.shop_id == shop_id)
    if karigar_id:
        stmt = stmt.where(Terms.karigar_id == karigar_id)
    if process:
        stmt = stmt.where(Terms.process == process)
    return list(session.scalars(stmt))
