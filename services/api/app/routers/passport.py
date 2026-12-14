"""Work Passport (build.md 5.9; M12).

GET  /.well-known/sonasetu-passport-key       the Ed25519 public key the verify page checks against
GET  /api/passport/{karigar_id}                the karigar's card: full summary (for them), consent, shares
PUT  /api/passport/{karigar_id}/consent        {"share_volume": bool, "share_ontime": bool, "share_wastage": bool}
POST /api/passport/{karigar_id}/share          {"audience": "lender", "days": 7} -> signed share token + verify URL
GET  /api/verify/{token}                       the exact signed text, its signature, and whether it has expired
"""
from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_session
from app.domain import passport as pp
from app.models import PassportShare

router = APIRouter(tags=["passport"])


@router.get("/.well-known/sonasetu-passport-key")
def key() -> dict:
    try:
        return pp.public_key()
    except pp.KeyMissing as e:
        raise HTTPException(503, str(e)) from e


def _consent_out(c) -> dict:
    return {"share_volume": bool(c.share_volume), "share_ontime": bool(c.share_ontime),
            "share_wastage": bool(c.share_wastage), "updated_at": c.updated_at.isoformat() if c.updated_at else None}


@router.get("/api/passport/{karigar_id}")
def card(karigar_id: uuid.UUID, session: Session = Depends(get_session)) -> dict:
    try:
        ident = pp.karigar_identity(session, karigar_id)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    c = pp.consent(session, karigar_id)
    session.commit()
    shares = session.scalars(select(PassportShare).where(PassportShare.karigar_id == karigar_id)
                             .order_by(PassportShare.expires_at.desc()).limit(10))
    return {"karigar_id": str(karigar_id), **ident, "summary": pp.summary(session, karigar_id), "consent": _consent_out(c),
            "fields": {k: list(v) for k, v in pp.FIELDS.items()},
            "shares": [{"token": s.token, "audience": s.audience, "expires_at": s.expires_at.isoformat() if s.expires_at else None,
                        "consented": (s.payload or {}).get("consented", [])} for s in shares]}


class ConsentIn(BaseModel):
    share_volume: bool | None = None
    share_ontime: bool | None = None
    share_wastage: bool | None = None


@router.put("/api/passport/{karigar_id}/consent")
def set_consent(karigar_id: uuid.UUID, body: ConsentIn, session: Session = Depends(get_session)) -> dict:
    try:
        pp.karigar_identity(session, karigar_id)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    return _consent_out(pp.set_consent(session, karigar_id, **body.model_dump()))


class ShareIn(BaseModel):
    audience: str = Field(default="lender", max_length=60)
    days: int = Field(default=pp.DEFAULT_DAYS, ge=1, le=90)


@router.post("/api/passport/{karigar_id}/share", status_code=201)
def share(karigar_id: uuid.UUID, body: ShareIn, session: Session = Depends(get_session)) -> dict:
    try:
        pp.karigar_identity(session, karigar_id)
        sh = pp.share(session, karigar_id, audience=body.audience, days=body.days)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    except pp.KeyMissing as e:
        raise HTTPException(503, str(e)) from e
    return {**pp.served(sh), "verify_path": f"/verify/{sh.token}", "expires_at": sh.expires_at.isoformat()}


@router.get("/api/verify/{token}")
def verify(token: str, session: Session = Depends(get_session)) -> dict:
    sh = session.get(PassportShare, token)
    if sh is None:
        raise HTTPException(404, "no passport with this link")
    return pp.served(sh)
