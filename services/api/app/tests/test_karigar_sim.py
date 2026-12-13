"""M8: karigar simulator (build.md 9.1, 15). Runs on the rule fallback so it needs no Lyzr or Sarvam key."""
import io
import math
import struct
import uuid
import wave
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.agents import runner, tools
from app.config import settings
from app.models import Confirmation, Message


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "LYZR_API_KEY", "")
    monkeypatch.setattr(settings, "SARVAM_API_KEY", "")
    monkeypatch.setattr(settings, "DEMO_SAFE_MODE", "auto")
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
    runner.configure(enabled=False)


def _issued(api, session, shop_id, karigar_id, mg=18235):
    due = (date.today() + timedelta(days=6)).isoformat()
    o = api.post("/api/orders", json={"shop_id": str(shop_id), "karigar_id": str(karigar_id), "process": "filigree",
                                      "due_date": due, "occasion_date": due}).json()
    r = api.post(f"/api/orders/{o['code']}/issue", json={
        "client_uuid": str(uuid.uuid4()), "client_created_at": "2026-12-13T10:00:00+05:30",
        "gross_mg": mg, "purity_ppt": 916})
    assert r.status_code == 200, r.text
    sent = tools.call(session, None, "send_message", {"order_code": o["code"], "to": "karigar",
                                                      "template": "issue_notice"})
    assert sent["ok"], sent
    return o["code"]


def _say(api, karigar_id, text, lang="bn"):
    r = api.post(f"/api/karigar-sim/{karigar_id}/inbound", data={"text": text, "lang": lang})
    assert r.status_code == 200, r.text
    return r.json()


def test_bengali_haan_confirms_the_issue_and_sends_a_receipt(api, session, shop_id, karigar_id):
    code = _issued(api, session, shop_id, karigar_id)
    t = api.get(f"/api/karigar-sim/{karigar_id}/thread").json()
    assert t["waiting"] == {"await": "confirm_entry", "order_code": code}
    assert t["messages"][-1]["template"] == "issue_notice" and "18.235" in t["messages"][-1]["text"]

    out = _say(api, karigar_id, "হ্যাঁ")
    assert out["intent"]["intent"] == "confirm_weight"
    assert out["confirmation"]["status"] == "confirmed" and out["confirmation"]["order_code"] == code
    assert out["reply"]["template"] == "confirm_receipt" and out["reply"]["language"] == "bn"
    assert "18.235" in out["reply"]["text"] and out["reply"]["voice"]
    assert api.get(f"/api/karigar-sim/{karigar_id}/thread").json()["waiting"] is None

    again = _say(api, karigar_id, "হ্যাঁ")                 # nothing left to confirm: no second confirmation
    assert again["confirmation"] is None
    assert session.scalars(select(Confirmation).where(Confirmation.karigar_id == karigar_id)).all().__len__() == 1


def test_a_different_weight_is_read_back_before_it_is_logged(api, session, shop_id, karigar_id):
    code = _issued(api, session, shop_id, karigar_id)
    first = _say(api, karigar_id, "না দাদা, 19.800 গ্রাম পেয়েছি")
    assert first["confirmation"] is None                   # nothing logged on a single unclear note
    assert first["reply"]["awaits"] == "confirm_dispute" and "19.800" in first["reply"]["text"]
    second = _say(api, karigar_id, "হ্যাঁ")
    assert second["confirmation"]["status"] == "disputed" and second["confirmation"]["order_code"] == code
    told = session.scalar(select(Message).where(Message.to_party == "jeweller", Message.text.contains("19.800")))
    assert told is not None                                 # the jeweller hears about it, in English


def test_no_to_the_read_back_asks_for_the_weight_again(api, session, shop_id, karigar_id):
    code = _issued(api, session, shop_id, karigar_id)
    _say(api, karigar_id, "না দাদা, 19.800 গ্রাম পেয়েছি")
    no = _say(api, karigar_id, "না")
    assert no["confirmation"] is None and no["reply"]["template"] == "ask_weight"
    # "how many grams?" needs a number: a bare yes does not confirm the ledger's weight
    yes = _say(api, karigar_id, "হ্যাঁ")
    assert yes["confirmation"] is None and yes["reply"]["template"] == "ask_weight"
    told = _say(api, karigar_id, "18.235 গ্রাম")
    assert told["confirmation"]["status"] == "confirmed" and told["confirmation"]["order_code"] == code


def test_plain_yes_and_no_are_read_from_our_question_not_the_model(monkeypatch, api, session, shop_id, karigar_id):
    """Even if the model calls a one-word answer 'other', the question we asked decides it."""
    from app.agents import fallbacks, voice_intent as vi
    real = fallbacks.voice_intent
    monkeypatch.setattr(vi.fallbacks, "voice_intent", lambda m: {**real(m), "intent": "other", "weight_g": None})
    _issued(api, session, shop_id, karigar_id)
    out = _say(api, karigar_id, "হ্যাঁ দাদা")
    assert out["intent"]["intent"] == "confirm_weight" and out["confirmation"]["status"] == "confirmed"
    assert any("plain yes" in g for g in out["guard"])


@pytest.mark.parametrize("text,lang,template", [
    ("भैया दो दिन और लगेंगे", "hi", "ack_delay_days"),
    ("ನನ್ನ ಕೂಲಿ ಯಾವಾಗ ಬರುತ್ತೆ", "kn", "ack_payment"),
])
def test_other_notes_are_acknowledged_in_the_karigars_language(api, session, shop_id, karigar_id, text, lang, template):
    _issued(api, session, shop_id, karigar_id)
    out = _say(api, karigar_id, text, lang)
    assert out["reply"]["template"] == template and out["reply"]["language"] == lang
    assert out["confirmation"] is None


def test_thread_marks_messages_delivered(api, session, shop_id, karigar_id):
    _issued(api, session, shop_id, karigar_id)
    rows = api.get(f"/api/karigar-sim/karigars?shop_id={shop_id}").json()
    me = next(k for k in rows if k["id"] == str(karigar_id))
    assert me["unread"] >= 1 and me["waiting"]["await"] == "confirm_entry"
    api.get(f"/api/karigar-sim/{karigar_id}/thread")
    me = next(k for k in api.get(f"/api/karigar-sim/karigars?shop_id={shop_id}").json() if k["id"] == str(karigar_id))
    assert me["unread"] == 0


def _wav(seconds=1.0, rate=16000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(3000 * math.sin(i / 8))) for i in range(int(seconds * rate))))
    return buf.getvalue()


def test_voice_note_without_server_speech_uses_the_phones_transcript(api, session, shop_id, karigar_id):
    _issued(api, session, shop_id, karigar_id)
    r = api.post(f"/api/karigar-sim/{karigar_id}/inbound", files={"audio": ("n.wav", _wav(), "audio/wav")},
                 data={"lang": "bn"})
    assert r.status_code == 200 and r.json()["need_transcript"] is True     # no key, nothing heard: ask the phone
    r = api.post(f"/api/karigar-sim/{karigar_id}/inbound", files={"audio": ("n.wav", _wav(), "audio/wav")},
                 data={"lang": "bn", "device_transcript": "হ্যাঁ"})
    out = r.json()
    assert out["inbound"]["heard_by"] == "device" and out["inbound"]["has_audio"]
    assert out["confirmation"]["status"] == "confirmed"
    a = api.get(f"/api/karigar-sim/messages/{out['inbound']['id']}/audio")
    assert a.status_code == 200 and a.content[:4] == b"RIFF"                 # the karigar's own note plays back
    assert api.get(f"/api/karigar-sim/messages/{out['reply']['id']}/audio").status_code == 503   # no TTS key


def test_bad_input_is_refused(api, karigar_id):
    assert api.post(f"/api/karigar-sim/{karigar_id}/inbound", data={"text": "", "lang": "bn"}).status_code == 422
    assert api.post(f"/api/karigar-sim/{karigar_id}/inbound", data={"text": "x", "lang": "fr"}).status_code == 422
    assert api.post(f"/api/karigar-sim/{uuid.uuid4()}/inbound", data={"text": "হ্যাঁ"}).status_code == 404
    assert len(api.get("/api/karigar-sim/samples").json()) == 6


def test_order_card_shows_the_karigars_word(api, session, shop_id, karigar_id):
    code = _issued(api, session, shop_id, karigar_id)
    assert api.get(f"/api/orders/{code}").json()["karigar_confirmation"]["status"] == "waiting"
    _say(api, karigar_id, "হ্যাঁ")
    c = api.get(f"/api/orders/{code}").json()["karigar_confirmation"]
    assert c["status"] == "confirmed" and c["method"] == "text via sim"
