"""Real WhatsApp over Meta's Cloud API (build.md 9, P1). The karigar thread stays the one in channels/karigar.py: the
simulator and WhatsApp are two doors onto it.

Out: every message the system queues for a karigar (events "message.queued", to == "karigar") is also sent as a text
to their phone, in a background thread. WhatsApp allows free-form text only within 24 hours of the karigar's last
message to the business number, so the karigar must write first (their first "hi" opens the window); outside it Meta
refuses with error 131047, which is kept on the message (meta.wa_error) and the thread is unaffected. No audio goes
out: WhatsApp does not play WAV and the cached speech is WAV.
In: the webhook (routers/whatsapp.py) hands each text or voice note to process_message(): the number is matched to a
karigar, a voice note is downloaded and heard by the same speech adapter as the simulator, and the words go to
handle_inbound() with channel "whatsapp". Replies come back out through the same event.
"""
from __future__ import annotations

import logging
import re
import threading
import uuid
from collections import OrderedDict
from datetime import datetime, timezone

import httpx
from sqlalchemy import select

from app import events
from app.channels import karigar as ch
from app.config import settings
from app.db import SessionLocal
from app.models import Karigar, Message, User

log = logging.getLogger("sonasetu.whatsapp")
GRAPH = "https://graph.facebook.com"
_seen: OrderedDict[str, None] = OrderedDict()           # Meta retries a call until it gets a 200: handle each message once
_lock = threading.Lock()


def enabled() -> bool:
    return bool(settings.WHATSAPP_ENABLED and settings.WHATSAPP_TOKEN and settings.WHATSAPP_PHONE_NUMBER_ID)


def digits(phone: str | None) -> str:
    """Phone as Meta writes it: country code, digits only. A bare 10-digit number is taken as Indian."""
    d = re.sub(r"\D", "", phone or "")
    return "91" + d if len(d) == 10 else d


def _headers() -> dict:
    return {"Authorization": f"Bearer {settings.WHATSAPP_TOKEN}"}


def _url(path: str) -> str:
    return f"{GRAPH}/{settings.WHATSAPP_API_VERSION}/{path}"


def send_text(to: str, body: str, client: httpx.Client | None = None) -> dict:
    c = client or httpx.Client(timeout=20)
    r = c.post(_url(f"{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"), headers=_headers(), json={
        "messaging_product": "whatsapp", "to": digits(to), "type": "text", "text": {"body": body[:4000]}})
    return {"status": r.status_code, "body": r.json() if r.content else {}}


def find_karigar(session, wa_from: str) -> uuid.UUID | None:
    """The karigar whose registered phone ends with the sender's last 10 digits."""
    tail = digits(wa_from)[-10:]
    for kid, phone in session.execute(select(Karigar.id, User.phone).join(User, User.id == Karigar.user_id)
                                      .where(User.phone.is_not(None))):
        if digits(phone)[-10:] == tail:
            return kid
    return None


def _deliver(message_id: str, karigar_id: str) -> None:
    with SessionLocal() as s:
        m, k = s.get(Message, uuid.UUID(message_id)), s.get(Karigar, uuid.UUID(karigar_id))
        u = s.get(User, k.user_id) if k and k.user_id else None
        if m is None or not u or not u.phone:
            return
        try:
            out = send_text(u.phone, m.text or "")
        except httpx.HTTPError as e:
            out = {"status": 0, "body": {"error": {"message": type(e).__name__}}}
        meta = dict(m.meta or {})
        if out["status"] == 200:
            meta["wa_id"] = (out["body"].get("messages") or [{}])[0].get("id")
            m.meta, m.channel = meta, "whatsapp"
        else:
            err = out["body"].get("error", {})
            meta["wa_error"] = f"{err.get('code', out['status'])}: {str(err.get('message', ''))[:160]}"
            m.meta = meta
            log.warning("WhatsApp send failed for %s: %s", message_id, meta["wa_error"])
        s.commit()


def _on_queued(_topic: str, p: dict) -> None:
    if enabled() and p.get("to") == "karigar" and p.get("karigar_id") and p.get("id"):
        threading.Thread(target=_deliver, args=(p["id"], p["karigar_id"]), daemon=True, name="wa-send").start()


def start() -> None:
    if enabled():
        events.subscribe("message.queued", _on_queued)
        log.info("WhatsApp channel on: karigar messages are sent to their phones")


def _media(media_id: str, client: httpx.Client) -> bytes:
    meta = client.get(_url(media_id), headers=_headers())
    meta.raise_for_status()
    data = client.get(meta.json()["url"], headers=_headers())
    data.raise_for_status()
    return data.content


def process_message(msg: dict, client: httpx.Client | None = None) -> str:
    """One inbound WhatsApp message (a `messages[]` item of the webhook). Returns what happened, for the logs."""
    wid = msg.get("id", "")
    with _lock:
        if wid in _seen:
            return "duplicate"
        _seen[wid] = None
        while len(_seen) > 500:
            _seen.popitem(last=False)
    kind = msg.get("type")
    if kind not in ("text", "audio"):
        return f"ignored {kind}"
    c = client or httpx.Client(timeout=30)
    with SessionLocal() as s:
        kid = find_karigar(s, msg.get("from", ""))
        if kid is None:
            return "unknown number"
        transcript, audio_path, heard, stt = None, None, "typed", None
        if kind == "text":
            transcript = (msg.get("text") or {}).get("body", "").strip()
        else:
            from app.ml import speech
            from app.routers.karigar_sim import MAX_BYTES, _dir
            try:
                raw = _media((msg.get("audio") or {})["id"], c)
                if len(raw) > MAX_BYTES:
                    raise ValueError("voice note too large")
                wav, seconds = speech.to_wav16k(raw)
                path = _dir("voice") / f"{uuid.uuid4()}.wav"
                path.write_bytes(wav)
                audio_path = str(path)
                stt = speech.get_speech().transcribe(wav, None)
                stt["seconds"] = round(seconds, 1)
                transcript, heard = stt.get("text") or None, stt.get("engine", "sarvam")
            except Exception as e:  # noqa: BLE001 - no key, bad audio, network: ask them to type it
                log.warning("WhatsApp voice note not heard: %s", e)
        if not transcript:
            try:
                send_text(msg["from"], "We could not hear that. Please send it again, or type it.", c)
            except httpx.HTTPError:
                pass
            return "not heard"
        try:
            ch.handle_inbound(s, karigar_id=kid, transcript=transcript, lang=None, audio_path=audio_path,
                              heard_by=heard, channel="whatsapp", stt=stt)
        except LookupError:
            return "no orders yet"
        return "handled"
