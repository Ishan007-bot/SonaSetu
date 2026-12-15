"""WhatsApp Cloud API webhook and setup (build.md 9, P1). See channels/whatsapp.py."""
from __future__ import annotations

import hashlib
import hmac
import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.channels import whatsapp as wa
from app.config import settings
from app.db import get_session
from app.models import Karigar, User

router = APIRouter(prefix="/api/whatsapp", tags=["whatsapp"])


@router.get("/status")
def status() -> dict:
    return {"enabled": wa.enabled(), "token_set": bool(settings.WHATSAPP_TOKEN),
            "phone_number_id_set": bool(settings.WHATSAPP_PHONE_NUMBER_ID),
            "signature_checked": bool(settings.WHATSAPP_APP_SECRET), "webhook": "/api/whatsapp/webhook"}


@router.get("/webhook")
def verify(request: Request):
    """Meta's one-time handshake when the webhook URL is saved in the app dashboard."""
    q = request.query_params
    if q.get("hub.mode") == "subscribe" and settings.WHATSAPP_VERIFY_TOKEN \
            and hmac.compare_digest(q.get("hub.verify_token", ""), settings.WHATSAPP_VERIFY_TOKEN):
        return PlainTextResponse(q.get("hub.challenge", ""))
    raise HTTPException(403, "verify token does not match")


@router.post("/webhook")
async def webhook(request: Request, background: BackgroundTasks) -> dict:
    raw = await request.body()
    if settings.WHATSAPP_APP_SECRET:
        want = "sha256=" + hmac.new(settings.WHATSAPP_APP_SECRET.encode(), raw, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(want, request.headers.get("X-Hub-Signature-256", "")):
            raise HTTPException(403, "bad signature")
    try:
        body = await request.json()
    except ValueError as e:
        raise HTTPException(400, "not JSON") from e
    n = 0
    for entry in body.get("entry", []):
        for change in entry.get("changes", []):
            for msg in (change.get("value") or {}).get("messages", []) or []:
                background.add_task(wa.process_message, msg)     # answer Meta at once; the agents take seconds
                n += 1
    return {"received": n}


class PhoneIn(BaseModel):
    phone: str


@router.put("/karigars/{kid}/phone")
def set_phone(kid: uuid.UUID, body: PhoneIn, session: Session = Depends(get_session)) -> dict:
    """The WhatsApp number of a karigar (country code and digits, or a 10-digit Indian number)."""
    k = session.get(Karigar, kid)
    u = session.get(User, k.user_id) if k and k.user_id else None
    if u is None:
        raise HTTPException(404, "karigar not found")
    d = wa.digits(body.phone)
    if not 11 <= len(d) <= 15:
        raise HTTPException(422, "a phone number with country code, like 919876543210")
    u.phone = "+" + d
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "that number belongs to someone else") from None
    return {"karigar_id": str(k.id), "phone": u.phone}
