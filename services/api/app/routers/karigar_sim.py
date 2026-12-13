"""Karigar WhatsApp simulator (build.md 9.1; M8). Same path as real WhatsApp: inbound note -> voice.received ->
Voice Intent Agent -> confirmation or acknowledgement -> a spoken receipt in the karigar's language.

GET  /api/karigar-sim/karigars?shop_id          who can be simulated, with what is waiting for them
GET  /api/karigar-sim/{karigar_id}/thread       the chat; marks our messages delivered
POST /api/karigar-sim/{karigar_id}/inbound      a voice note (audio) and/or text; device_transcript when the
                                                phone's own recogniser heard it (no Sarvam key)
GET  /api/karigar-sim/messages/{id}/audio       the karigar's note, or our reply spoken (Sarvam TTS, cached)
GET  /api/karigar-sim/samples                   six ready notes (hi, bn, kn) for a noisy room (build.md 12)
"""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import events
from app.channels import karigar as ch
from app.config import settings
from app.db import get_session
from app.ml import speech
from app.models import Karigar, Message, Order, User

router = APIRouter(prefix="/api/karigar-sim", tags=["karigar-sim"])
MAX_BYTES = 8 * 1024 * 1024

SAMPLES = [
    {"id": "bn-yes", "lang": "bn", "text": "হ্যাঁ", "say": "yes"},
    {"id": "bn-less", "lang": "bn", "text": "না দাদা, উনিশ দশমিক আট গ্রাম পেয়েছি", "say": "no, I got 19.8 g"},
    {"id": "hi-yes", "lang": "hi", "text": "हाँ जी, सही है", "say": "yes, correct"},
    {"id": "hi-late", "lang": "hi", "text": "भैया दो दिन और लगेंगे", "say": "two more days"},
    {"id": "kn-yes", "lang": "kn", "text": "ಹೌದು, ಸರಿ ಇದೆ", "say": "yes, correct"},
    {"id": "kn-pay", "lang": "kn", "text": "ನನ್ನ ಕೂಲಿ ಯಾವಾಗ ಬರುತ್ತೆ", "say": "when will my wages come"},
]


def _dir(name: str) -> Path:
    p = Path(settings.STORAGE_DIR) / name
    p.mkdir(parents=True, exist_ok=True)
    return p


@router.get("/samples")
def samples() -> list[dict]:
    return SAMPLES


@router.get("/karigars")
def karigars(shop_id: uuid.UUID | None = None, session: Session = Depends(get_session)) -> list[dict]:
    q = select(Karigar, User.name).join(User, User.id == Karigar.user_id, isouter=True)
    if shop_id:
        q = q.where(Karigar.id.in_(select(Order.karigar_id).where(Order.shop_id == shop_id)))
    else:
        q = q.where(Karigar.id.in_(select(Order.karigar_id)))
    out = []
    for k, name in session.execute(q.order_by(User.name)):
        waiting = ch.awaiting(session, k.id)
        unread = session.scalar(select(func.count()).select_from(Message).where(
            Message.karigar_id == k.id, Message.direction == "out", Message.to_party == "karigar",
            Message.delivered_at.is_(None))) or 0
        out.append({"id": str(k.id), "name": name, "languages": k.languages, "skills": k.skills,
                    "waiting": None if waiting is None else {"await": waiting.meta["await"],
                                                             "order_code": waiting.meta.get("order_code")},
                    "unread": unread})
    return out


@router.get("/{karigar_id}/thread")
def thread(karigar_id: uuid.UUID, session: Session = Depends(get_session)) -> dict:
    try:
        who = ch.karigar_view(session, karigar_id)
    except LookupError as e:
        raise HTTPException(404, str(e)) from e
    rows = list(session.scalars(select(Message).where(
        Message.karigar_id == karigar_id,
        ((Message.direction == "out") & (Message.to_party == "karigar")) | (Message.direction == "in"))
        .order_by(Message.created_at.desc()).limit(60)))
    rows.reverse()
    codes = dict(session.execute(select(Order.id, Order.code).where(
        Order.id.in_([m.order_id for m in rows if m.order_id]))).all())
    now = datetime.now(timezone.utc)
    newly = [m for m in rows if m.direction == "out" and m.delivered_at is None]
    for m in newly:
        m.delivered_at = now
        m.status = "delivered"
    if newly:
        session.commit()
        for m in newly:
            events.publish("message.delivered", {"id": str(m.id), "shop_id": str(m.shop_id) if m.shop_id else None,
                                                 "karigar_id": str(karigar_id)})
    waiting = ch.awaiting(session, karigar_id)
    return {"karigar": who, "speech": speech.status(),
            "waiting": None if waiting is None else {"await": waiting.meta["await"],
                                                     "order_code": waiting.meta.get("order_code")},
            "messages": [ch.message_out(m, codes.get(m.order_id)) for m in rows]}


@router.post("/{karigar_id}/inbound")
async def inbound(karigar_id: uuid.UUID, audio: UploadFile | None = File(None), text: str | None = Form(None),
                  device_transcript: str | None = Form(None), lang: str | None = Form(None),
                  session: Session = Depends(get_session)) -> dict:
    if lang and lang not in ("hi", "bn", "kn", "ta", "en"):
        raise HTTPException(422, "lang must be hi, bn, kn, ta or en")
    if session.get(Karigar, karigar_id) is None:
        raise HTTPException(404, "karigar not found")
    note_id = uuid.uuid4()
    audio_path, stt, heard_by, transcript = None, None, "typed", (text or "").strip() or None
    if audio is not None:
        data = await audio.read()
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "voice note too large (max 8 MB)")
        try:
            wav, seconds = speech.to_wav16k(data)
        except speech.AudioError as e:
            raise HTTPException(422, str(e)) from e
        if seconds > speech.MAX_SECONDS:
            raise HTTPException(422, f"voice note is {seconds:.0f} s; keep it under {speech.MAX_SECONDS} s")
        path = _dir("voice") / f"{note_id}.wav"
        path.write_bytes(wav)
        audio_path = str(path)
        try:
            stt = await run_in_threadpool(lambda: speech.get_speech().transcribe(wav, lang))
            stt["seconds"] = round(seconds, 1)
            transcript, heard_by = stt["text"] or None, stt.get("engine", "sarvam")
            lang = lang or stt.get("lang")
        except Exception as e:  # noqa: BLE001  no key, no credit, network: use what the phone heard, if anything
            if device_transcript and device_transcript.strip():
                transcript, heard_by = device_transcript.strip(), "device"
                stt = {"engine": "device", "seconds": round(seconds, 1), "text": transcript, "lang": lang,
                       "note": f"server speech unavailable: {e}"}
            else:
                return {"need_transcript": True, "reason": str(e), "seconds": round(seconds, 1)}
        if not transcript:                       # the server heard silence or noise: try the phone, else ask
            if device_transcript and device_transcript.strip():
                transcript, heard_by = device_transcript.strip(), "device"
                stt = {**(stt or {}), "engine": "device", "text": transcript,
                       "note": "server speech heard nothing; the phone's transcript was used"}
            else:
                return {"need_transcript": True, "reason": "nothing was heard in the note", "seconds": round(seconds, 1)}
    if not transcript:
        raise HTTPException(422, "send a voice note or text")
    try:
        return await run_in_threadpool(lambda: ch.handle_inbound(
            session, karigar_id=karigar_id, transcript=transcript, lang=lang, audio_path=audio_path,
            heard_by=heard_by, channel="sim", stt=stt))
    except LookupError as e:
        raise HTTPException(409, str(e)) from e


def _tts_cached(text: str, lang: str) -> bytes:
    key = hashlib.sha256(f"{lang}|{text}".encode()).hexdigest()[:32]
    path = _dir("tts") / f"{key}.wav"
    if path.exists():
        return path.read_bytes()
    audio = speech.get_speech().speak(text, lang)
    path.write_bytes(audio)
    return audio


@router.get("/messages/{message_id}/audio")
async def message_audio(message_id: uuid.UUID, session: Session = Depends(get_session)):
    m = session.get(Message, message_id)
    if m is None:
        raise HTTPException(404, "message not found")
    if m.direction == "in":
        if not m.audio_path or not Path(m.audio_path).exists():
            raise HTTPException(404, "this note has no audio")
        return FileResponse(m.audio_path, media_type="audio/wav")
    try:
        audio = await run_in_threadpool(lambda: _tts_cached(m.text or "", m.language or "hi"))
    except speech.SpeechUnavailable as e:
        raise HTTPException(503, f"no server voice: {e}") from e
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "public, max-age=86400"})
