"""M6: number normaliser, rule-based intent, guard, Lyzr client (mocked: no network), audio, voice API."""
import io
import json
import math
import struct
import uuid
import wave

import httpx
import pytest

from app.agents import fallbacks, lyzr_client, replay
from app.agents import voice_intent as vi
from app.agents.contracts import VoiceIntent
from app.config import settings
from app.ml import numbers, speech

ONE = [{"code": "A-1042", "expected_weight_g": 19.907}]
TWO = ONE + [{"code": "A-1043", "expected_weight_g": 12.345}]


# ---------------------------------------------------------------- numbers

@pytest.mark.parametrize("text,want", [
    ("unnees point nau sau saat gram", "19.907"),                   # build.md's own example
    ("उन्नीस पॉइंट नौ सौ सात ग्राम", "19.907"),
    ("उन्नीस दशमलव नौ शून्य सात", "19.907"),
    ("উনিশ দশমিক নয়শো সাত গ্রাম", "19.907"),                         # Bengali fused hundreds
    ("উনিশ পয়েন্ট নয় শূন্য সাত", "19.907"),
    ("ಹತ್ತೊಂಬತ್ತು ಪಾಯಿಂಟ್ ಒಂಬತ್ತು ಸೊನ್ನೆ ಏಳು ಗ್ರಾಂ", "19.907"),
    ("ಇಪ್ಪತ್ತೊಂದು ಪಾಯಿಂಟ್ ಐದು", "21.5"),                             # fused Kannada tens + unit
    ("ಇಪ್ಪತ್ಮೂರು", "23"),
    ("hattombattu point ombattu sonne elu", "19.907"),
    ("nineteen point nine zero seven grams", "19.907"),
    ("19 gram 907 milligram", "19.907"),
    ("unnees gram nau sau saat milligram", "19.907"),
    ("१९.९०७ ग्राम", "19.907"),                                       # native digits
    ("১৯.৯০৭ গ্রাম", "19.907"),
    ("chhabbees point zero paanch", "26.05"),                        # leading zero after the point
    ("ek sau aur saat gram", "107"),
    ("750 mg", "0.75"),
])
def test_spoken_weights(text, want):
    got = [str(c.grams.normalize()) for c in numbers.parse_numbers(text)]
    assert want in got, got


def test_order_number_and_day_counts_are_not_weights():
    c = numbers.weight_candidates("A-1042 ka sona 19.907 gram, teen din aur", "hi", exclude={1042})
    assert [str(x.grams) for x in c] == ["19.907"]
    assert numbers.delay_days("A-1042 में तीन दिन और लगेंगे") == 3
    assert numbers.delay_days("আরও দুই দিন লাগবে") == 2
    assert numbers.delay_days("ಇನ್ನೂ ನಾಲ್ಕು ದಿನ ಬೇಕು") == 4


def test_script_language():
    assert numbers.detect_script_language("উনিশ গ্রাম") == "bn"
    assert numbers.detect_script_language("ಸರಿ ಇದೆ") == "kn"
    assert numbers.detect_script_language("सही है") == "hi"
    assert numbers.detect_script_language("sahi hai") is None


# ---------------------------------------------------------------- fallback + guard

def _fb(text, lang, orders=ONE):
    return fallbacks.voice_intent(vi.build_message(text, lang, "karigar", orders))


def test_fallback_intents():
    assert _fb("A-1042 का सोना उन्नीस पॉइंट नौ सौ सात ग्राम मिला, सही है", "hi")["intent"] == "confirm_weight"
    assert _fb("A-1042-এর সোনা উনিশ দশমিক নয়শো সাত গ্রাম পেয়েছি, ঠিক আছে", "bn")["intent"] == "confirm_weight"
    d = _fb("sahi nahi hai, unnees point aath gram", "hi")
    assert d["intent"] == "dispute_weight" and d["weight_g"] == 19.8
    late = _fb("ಇನ್ನೂ ನಾಲ್ಕು ದಿನ ಬೇಕು", "kn")
    assert (late["intent"], late["delay_days"]) == ("report_delay", 4)
    assert _fb("দাদা, মজুরির টাকা কবে দেবেন?", "bn")["intent"] == "ask_payment"
    assert _fb("আজ বাজারে খুব ভিড় ছিল", "bn")["intent"] == "other"
    two = _fb("haan barah point teen chaar paanch gram", "hi", TWO)
    assert two["weight_g"] == 12.345 and two["reply_text"].endswith("?")
    VoiceIntent.model_validate(two)                       # the fallback keeps the agent's contract


def test_fallback_tells_the_final_account_from_a_weight():
    # "theek / ঠিক / ಸರಿ" about the hisab approves the account; it is not a weight confirmation
    assert _fb("हिसाब ठीक है मैं मंज़ूर करता हूँ", "hi")["intent"] == "approve_settlement"
    assert _fb("হিসাব ঠিক আছে, আমি রাজি", "bn")["intent"] == "approve_settlement"
    assert _fb("ಲೆಕ್ಕ ಸರಿ ಇದೆ ಒಪ್ಪುತ್ತೇನೆ", "kn")["intent"] == "approve_settlement"
    assert _fb("ಈ ಲೆಕ್ಕ ಸರಿ ಇಲ್ಲ ಒಪ್ಪಲ್ಲ", "kn")["intent"] == "reject_settlement"
    assert _fb("এই হিসাব মানি না, মজুরি কম ধরা হয়েছে", "bn")["intent"] == "reject_settlement"
    assert _fb("मेरा पेमेंट कब आएगा", "hi")["intent"] == "ask_payment"
    assert _fb("ಕೆಲಸ ಅರ್ಧ ಆಗಿದೆ", "kn")["intent"] == "report_progress"


def test_a_lone_small_number_word_is_a_count_not_a_weight():
    msg = vi.build_message("एक दूसरे सेठ का भी काम कर रहा हूँ आजकल", "hi", "karigar", ONE)
    assert msg["NUMBER_CANDIDATES"] == []
    assert fallbacks.voice_intent(msg)["intent"] == "declare_offplatform_work"
    # a weight with a unit or a decimal still counts
    assert vi.build_message("पाँच ग्राम", "hi", "karigar", ONE)["NUMBER_CANDIDATES"][0]["grams"] == 5.0


def test_guard_never_lets_an_invented_number_through():
    msg = vi.build_message("haan sahi hai", "hi", "karigar", ONE)     # no number spoken
    data, notes = vi.guard({"intent": "confirm_weight", "order_code": "A-9999", "weight_g": 19.907,
                            "language": "hi", "confidence": 0.9, "reply_text": "x?"}, msg)
    assert data["weight_g"] is None and data["confidence"] <= 0.4
    assert data["order_code"] == "A-1042"                  # unknown order dropped, single open order used
    assert len(notes) == 2


def test_guard_turns_a_wrong_confirmation_into_a_dispute():
    msg = vi.build_message("unnees point aath gram, theek hai", "hi", "karigar", ONE)
    data, _ = vi.guard({"intent": "confirm_weight", "order_code": "A-1042", "weight_g": 19.8, "language": "hi",
                        "confidence": 0.9, "reply_text": "x?"}, msg)
    assert data["intent"] == "dispute_weight" and data["difference_mg"] == -107


# ---------------------------------------------------------------- Lyzr client (mock transport)

GOOD = {"intent": "confirm_weight", "order_code": "A-1042", "weight_g": 19.907, "delay_days": None,
        "language": "hi", "confidence": 0.95, "reply_text": "A-1042, 19.907 ग्राम, सही है?"}


@pytest.fixture
def lyzr_on(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "LYZR_API_KEY", "test-key")
    monkeypatch.setattr(settings, "DEMO_SAFE_MODE", "auto")
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
    monkeypatch.setattr(lyzr_client.registry, "agent_id", lambda k: "agent-123")


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_lyzr_live_answer_is_validated_and_recorded(lyzr_on):
    seen = {}

    def handler(req):
        seen.update(json.loads(req.content), key=req.headers["x-api-key"], path=req.url.path)
        return httpx.Response(200, json={"response": "Sure:\n```json\n" + json.dumps(GOOD, ensure_ascii=False) + "\n```"})

    msg = {"transcript": "t"}
    r = lyzr_client.chat("voice_intent", msg, session_id="s", user_id="u", contract=VoiceIntent,
                         fallback=lambda m: {"x": 1}, client=_client(handler))
    assert r.mode == "live" and r.data["weight_g"] == 19.907
    assert seen["path"] == "/v3/inference/chat/" and seen["key"] == "test-key" and seen["agent_id"] == "agent-123"
    assert replay.get("voice_intent", msg) == r.data


def test_lyzr_bad_json_is_retried_once_then_falls_back(lyzr_on):
    calls = []

    def handler(req):
        calls.append(json.loads(json.loads(req.content)["message"]))
        return httpx.Response(200, json={"response": '{"intent": "maybe"}'})

    r = lyzr_client.chat("voice_intent", {"transcript": "t"}, session_id="s", user_id="u", contract=VoiceIntent,
                         fallback=lambda m: {"fallback": True}, client=_client(handler))
    assert len(calls) == 2 and "_fix" in calls[1]          # the retry tells the model what was wrong
    assert r.mode == "fallback" and r.data == {"fallback": True} and "contract" in r.error


def test_lyzr_outage_and_missing_config_fall_back(lyzr_on, monkeypatch):
    def down(req):
        raise httpx.ConnectTimeout("slow")

    r = lyzr_client.chat("voice_intent", {}, session_id="s", user_id="u", contract=VoiceIntent,
                         fallback=lambda m: {"fb": 1}, client=_client(down))
    assert r.mode == "fallback" and "unreachable" in r.error
    monkeypatch.setattr(settings, "LYZR_API_KEY", "")
    r = lyzr_client.chat("voice_intent", {}, session_id="s", user_id="u", contract=VoiceIntent,
                         fallback=lambda m: {"fb": 1})
    assert r.mode == "fallback" and "key" in r.error


def test_replay_mode_never_calls_out(lyzr_on, monkeypatch):
    msg = {"transcript": "recorded"}
    replay.record("voice_intent", msg, GOOD)
    monkeypatch.setattr(settings, "DEMO_SAFE_MODE", "replay")

    def boom(req):
        raise AssertionError("replay must not call Lyzr")

    r = lyzr_client.chat("voice_intent", {**msg, "run_id": "x"}, session_id="s", user_id="u", contract=VoiceIntent,
                         fallback=lambda m: {}, client=_client(boom))
    assert r.mode == "replay" and r.data == GOOD


# ---------------------------------------------------------------- audio

def _tone_wav(seconds=1.5, rate=44100):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        frames = b"".join(struct.pack("<hh", int(8000 * math.sin(i / 20)), 0) for i in range(int(seconds * rate)))
        w.writeframes(frames)
    return buf.getvalue()


def _webm_opus(seconds=1.2):
    import av
    import numpy as np

    buf = io.BytesIO()
    out = av.open(buf, "w", format="webm")
    st = out.add_stream("libopus", rate=48000, layout="mono")
    n = int(48000 * seconds)
    pcm = (np.sin(np.arange(n) / 30) * 8000).astype(np.int16).reshape(1, -1)
    frame = av.AudioFrame.from_ndarray(pcm, format="s16", layout="mono")
    frame.sample_rate = 48000
    for p in st.encode(frame):
        out.mux(p)
    for p in st.encode(None):
        out.mux(p)
    out.close()
    return buf.getvalue()


def test_audio_is_converted_to_16k_mono():
    for data in (_tone_wav(), _webm_opus()):
        wav, seconds = speech.to_wav16k(data)
        with wave.open(io.BytesIO(wav)) as w:
            assert (w.getnchannels(), w.getframerate(), w.getsampwidth()) == (1, 16000, 2)
        assert 1.0 <= seconds <= 1.7
    with pytest.raises(speech.AudioError):
        speech.to_wav16k(b"not audio at all")


# ---------------------------------------------------------------- API

@pytest.fixture
def lyzr_off(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "LYZR_API_KEY", "")
    monkeypatch.setattr(settings, "SARVAM_API_KEY", "")
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))


def _order(api, shop_id, karigar_id):
    o = api.post("/api/orders", json={"shop_id": str(shop_id), "karigar_id": str(karigar_id),
                                      "process": "filigree"}).json()
    r = api.post(f"/api/orders/{o['code']}/issue", json={
        "client_uuid": str(uuid.uuid4()), "client_created_at": "2026-12-13T10:00:00+05:30",
        "gross_mg": 19907, "purity_ppt": 916, "qr_token_seen": o["qr_token"]})
    assert r.status_code == 200, r.text
    return o["code"]


def test_typed_note_uses_ledger_context_and_logs_a_run(api, session, shop_id, karigar_id, lyzr_off):
    from app.models import AgentRun, AgentStep
    code = _order(api, shop_id, karigar_id)
    r = api.post("/api/voice/notes", data={"shop_id": str(shop_id), "karigar_id": str(karigar_id),
                                           "transcript": "উনিশ দশমিক নয়শো সাত গ্রাম পেয়েছি, ঠিক আছে"})
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["mode"] == "fallback" and out["language"] == "bn"
    i = out["intent"]
    assert (i["intent"], i["order_code"], i["weight_g"], i["matches_expected"]) == ("confirm_weight", code, 19.907, True)
    run = session.get(AgentRun, uuid.UUID(out["run_id"]))
    assert run.agent == "voice_intent" and run.mode == "fallback" and run.order_id is not None
    tools = [s.tool for s in session.query(AgentStep).filter_by(run_id=run.id).order_by(AgentStep.id)]
    assert tools == ["numbers.normalise", "fallback.voice_intent"]


def test_audio_without_speech_engine_asks_for_text(api, shop_id, lyzr_off):
    r = api.post("/api/voice/notes", data={"shop_id": str(shop_id)},
                 files={"audio": ("n.webm", _webm_opus(), "audio/webm")})
    assert r.status_code == 200 and r.json()["need_transcript"] is True
    note = r.json()
    assert api.get(note["audio_url"]).headers["content-type"] == "audio/wav"
    assert api.post("/api/voice/notes", data={"shop_id": str(shop_id)}).status_code == 422
    assert api.post("/api/voice/speak", json={"text": "hi", "lang": "hi"}).status_code == 503
    st = api.get("/api/voice/status").json()
    assert st["speech"]["stt"] is False and "SARVAM" in st["speech"]["reason"]


def test_samples_need_consent_and_are_labelled(api, monkeypatch, tmp_path):
    from app.routers import voice
    monkeypatch.setattr(voice, "SAMPLES_DIR", tmp_path)
    monkeypatch.setattr(voice, "LABELS", tmp_path / "labels.csv")
    prompts = api.get("/api/voice/prompts").json()
    assert len(prompts) == 20 and {p["lang"] for p in prompts} == {"hi", "bn", "kn"}
    files = {"audio": ("n.webm", _webm_opus(), "audio/webm")}
    assert api.post("/api/voice/samples", data={"prompt_id": "bn-01", "consent": "false"}, files=files).status_code == 422
    r = api.post("/api/voice/samples", data={"prompt_id": "bn-01", "consent": "true"}, files=files)
    assert r.status_code == 200, r.text
    assert r.json()["collected"] == {"bn-01": 1}
    row = (tmp_path / "labels.csv").read_text(encoding="utf-8").splitlines()[1]
    assert "confirm_weight" in row and "19.907" in row
