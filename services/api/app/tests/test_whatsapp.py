"""WhatsApp Cloud API channel: handshake, signature, number matching, inbound text and voice, outbound send."""
import hashlib
import hmac
import json
import uuid

import pytest
from sqlalchemy import select

from app.channels import karigar as ch
from app.channels import whatsapp as wa
from app.config import settings
from app.models import Karigar, Message, User


@pytest.fixture(autouse=True)
def _cfg(monkeypatch, Session):
    monkeypatch.setattr(settings, "WHATSAPP_ENABLED", True)
    monkeypatch.setattr(settings, "WHATSAPP_TOKEN", "tok")
    monkeypatch.setattr(settings, "WHATSAPP_PHONE_NUMBER_ID", "123")
    monkeypatch.setattr(settings, "WHATSAPP_VERIFY_TOKEN", "verify-me")
    monkeypatch.setattr(settings, "WHATSAPP_APP_SECRET", "")
    monkeypatch.setattr(wa, "SessionLocal", Session)
    wa._seen.clear()


def _fresh() -> str:
    return "9" + str(uuid.uuid4().int)[:9]                                    # ten digits, new every call


def _phone(api, karigar_id, phone=None):
    phone = phone or _fresh()
    r = api.put(f"/api/whatsapp/karigars/{karigar_id}/phone", json={"phone": phone})
    assert r.status_code == 200, r.text
    return r.json()["phone"]


def test_handshake_and_signature(api, monkeypatch):
    ok = api.get("/api/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "42"})
    assert ok.status_code == 200 and ok.text == "42"
    assert api.get("/api/whatsapp/webhook", params={"hub.mode": "subscribe", "hub.verify_token": "no", "hub.challenge": "42"}).status_code == 403
    monkeypatch.setattr(settings, "WHATSAPP_APP_SECRET", "s3cret")
    body = json.dumps({"entry": []}).encode()
    sig = "sha256=" + hmac.new(b"s3cret", body, hashlib.sha256).hexdigest()
    assert api.post("/api/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": "sha256=bad"}).status_code == 403
    assert api.post("/api/whatsapp/webhook", content=body, headers={"X-Hub-Signature-256": sig}).json() == {"received": 0}


def test_number_matching_ignores_formatting(api, session, karigar_id):
    ten = _fresh()
    _phone(api, karigar_id, ten)                                             # a bare Indian number is stored with +91
    assert session.scalar(select(User.phone).join(Karigar, Karigar.user_id == User.id).where(Karigar.id == karigar_id)) == "+91" + ten
    assert wa.find_karigar(session, "91" + ten) == karigar_id
    assert wa.find_karigar(session, f"+91 {ten[:5]}-{ten[5:]}") == karigar_id
    assert wa.find_karigar(session, "919999999999") is None
    assert api.put(f"/api/whatsapp/karigars/{karigar_id}/phone", json={"phone": "12"}).status_code == 422


def test_inbound_text_goes_to_the_karigar_thread_once(api, karigar_id, monkeypatch):
    phone = _phone(api, karigar_id)
    seen = []
    monkeypatch.setattr(ch, "handle_inbound", lambda s, **k: seen.append(k) or {})
    msg = {"id": "wamid.1", "from": phone.lstrip("+"), "type": "text", "text": {"body": "हाँ"}}
    payload = {"entry": [{"changes": [{"value": {"messages": [msg]}}]}]}
    assert api.post("/api/whatsapp/webhook", json=payload).json() == {"received": 1}
    assert api.post("/api/whatsapp/webhook", json=payload).json() == {"received": 1}      # Meta retried: handled once
    assert len(seen) == 1 and seen[0]["karigar_id"] == karigar_id and seen[0]["transcript"] == "हाँ" \
        and seen[0]["channel"] == "whatsapp"
    assert wa.process_message({"id": "wamid.2", "from": "910000000000", "type": "text", "text": {"body": "x"}}) == "unknown number"
    assert wa.process_message({"id": "wamid.3", "from": phone.lstrip("+"), "type": "image"}) == "ignored image"


def test_voice_note_is_downloaded_and_heard(api, karigar_id, monkeypatch, tmp_path):
    phone = _phone(api, karigar_id)
    from app.ml import speech
    from app.routers import karigar_sim
    monkeypatch.setattr(karigar_sim, "_dir", lambda name: tmp_path)
    monkeypatch.setattr(wa, "_media", lambda mid, c: b"audio-bytes")
    monkeypatch.setattr(speech, "to_wav16k", lambda raw: (b"wav", 2.0))

    class Heard:
        def transcribe(self, wav, lang):
            return {"text": "হ্যাঁ", "engine": "sarvam", "lang": "bn"}
    monkeypatch.setattr(speech, "get_speech", lambda: Heard())
    seen = []
    monkeypatch.setattr(ch, "handle_inbound", lambda s, **k: seen.append(k) or {})
    out = wa.process_message({"id": "wamid.v", "from": phone.lstrip("+"), "type": "audio", "audio": {"id": "m1"}})
    assert out == "handled" and seen[0]["transcript"] == "হ্যাঁ" and seen[0]["audio_path"] and seen[0]["heard_by"] == "sarvam"


def test_queued_message_is_sent_to_the_phone_and_failure_is_kept(api, session, shop_id, karigar_id, monkeypatch):
    phone = _phone(api, karigar_id)
    m = Message(id=uuid.uuid4(), shop_id=shop_id, karigar_id=karigar_id, to_party="karigar", language="hi",
                template="issue_notice", text="A-1042: 19.907 g", voice=True, status="queued", direction="out")
    session.add(m)
    session.commit()
    sent = []
    results = iter([{"status": 200, "body": {"messages": [{"id": "wamid.out"}]}},
                    {"status": 400, "body": {"error": {"code": 131047, "message": "outside the 24 hour window"}}}])
    monkeypatch.setattr(wa, "send_text", lambda to, body, client=None: sent.append((to, body)) or next(results))
    wa._deliver(str(m.id), str(karigar_id))
    session.expire_all()
    got = session.get(Message, m.id)
    assert sent == [(phone, "A-1042: 19.907 g")] and got.channel == "whatsapp" and got.meta["wa_id"] == "wamid.out"
    wa._deliver(str(m.id), str(karigar_id))
    session.expire_all()
    assert "131047" in session.get(Message, m.id).meta["wa_error"]
