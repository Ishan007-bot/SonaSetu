"""Speech adapter (build.md 6.4): speech-to-text and text-to-speech behind one interface.

Audio in: browser MediaRecorder (webm/opus), WhatsApp (ogg/opus), or any file a phone records, is decoded
to 16 kHz mono 16-bit WAV with PyAV (the FFmpeg libraries, bundled), the equivalent of
`ffmpeg -ac 1 -ar 16000`.

Engines, chosen by SPEECH_ENGINE:
- sarvam          Sarvam AI. Speech-to-text: saaras:v4 in "transcribe" mode, which writes numbers as digits.
                  Text-to-speech: bulbul:v3. Needs SARVAM_API_KEY.
- indicconformer  AI4Bharat IndicConformer run locally (free, slower on CPU). Needs torch + transformers,
                  which are not in the default image: see README, "Free speech engine".
"""
from __future__ import annotations

import base64
import io
import logging
import wave
from typing import Protocol

from app.config import settings

log = logging.getLogger(__name__)

SARVAM_BASE = "https://api.sarvam.ai"
SARVAM_STT_MODEL = "saaras:v4"
SARVAM_TTS_MODEL = "bulbul:v3"
SARVAM_TTS_SPEAKER = "shubh"                 # a bulbul:v3 voice; speakers are model-specific
LANG_CODES = {"hi": "hi-IN", "bn": "bn-IN", "kn": "kn-IN", "ta": "ta-IN", "en": "en-IN"}
MAX_SECONDS = 30                             # Sarvam's sync endpoint is for notes under 30 s


class SpeechUnavailable(RuntimeError):
    """No engine can run (no key, or the local model is not installed). Callers fall back to typed text."""


class AudioError(ValueError):
    """The upload is not audio we can decode."""


# ---------------------------------------------------------------- audio


def to_wav16k(data: bytes) -> tuple[bytes, float]:
    """Any container/codec FFmpeg knows -> 16 kHz mono s16 WAV. Returns (wav bytes, seconds)."""
    import av  # PyAV

    try:
        container = av.open(io.BytesIO(data))
    except Exception as e:  # noqa: BLE001
        raise AudioError(f"not an audio file: {e}") from e
    stream = next((s for s in container.streams if s.type == "audio"), None)
    if stream is None:
        raise AudioError("the file has no audio track")
    resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
    pcm = bytearray()
    try:
        for frame in container.decode(stream):
            for out in resampler.resample(frame):
                pcm += out.to_ndarray().tobytes()
        for out in resampler.resample(None):
            pcm += out.to_ndarray().tobytes()
    except Exception as e:  # noqa: BLE001
        raise AudioError(f"could not decode the audio: {e}") from e
    finally:
        container.close()
    if not pcm:
        raise AudioError("the recording is empty")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(bytes(pcm))
    return buf.getvalue(), len(pcm) / 2 / 16000


# ---------------------------------------------------------------- engines


class Speech(Protocol):
    name: str

    def transcribe(self, wav16k: bytes, lang_hint: str | None) -> dict: ...   # {text, lang, conf}
    def speak(self, text: str, lang: str) -> bytes: ...                        # wav


class SarvamSpeech:
    name = "sarvam"

    def __init__(self, key: str):
        if not key:
            raise SpeechUnavailable("SARVAM_API_KEY is empty")
        self.key = key

    def transcribe(self, wav16k: bytes, lang_hint: str | None) -> dict:
        import httpx

        data = {"model": SARVAM_STT_MODEL, "mode": "transcribe",
                "language_code": LANG_CODES.get(lang_hint or "", "unknown")}
        r = httpx.post(f"{SARVAM_BASE}/speech-to-text", headers={"api-subscription-key": self.key},
                       data=data, files={"file": ("note.wav", wav16k, "audio/wav")}, timeout=30)
        if r.status_code in (401, 403):
            raise SpeechUnavailable("Sarvam refused the API key")
        if r.status_code == 402:
            raise SpeechUnavailable("Sarvam credits are used up")
        r.raise_for_status()
        j = r.json()
        code = (j.get("language_code") or "").split("-")[0] or lang_hint
        conf = j.get("language_probability")
        return {"text": (j.get("transcript") or "").strip(), "lang": code,
                "conf": float(conf) if conf is not None else None, "engine": self.name,
                "request_id": j.get("request_id")}

    def speak(self, text: str, lang: str) -> bytes:
        import httpx

        r = httpx.post(f"{SARVAM_BASE}/text-to-speech", headers={"api-subscription-key": self.key},
                       json={"text": text[:2500], "language_code": LANG_CODES.get(lang, "hi-IN"),
                             "model": SARVAM_TTS_MODEL, "speaker": SARVAM_TTS_SPEAKER,
                             "speech_sample_rate": 22050}, timeout=30)
        if r.status_code in (401, 403, 402):
            raise SpeechUnavailable(f"Sarvam text-to-speech refused ({r.status_code})")
        r.raise_for_status()
        audios = r.json().get("audios") or []
        if not audios:
            raise SpeechUnavailable("Sarvam returned no audio")
        return base64.b64decode(audios[0])


class IndicConformerSpeech:
    """AI4Bharat IndicConformer 600M multilingual, on CPU. Loaded once, on first use."""
    name = "indicconformer"
    MODEL = "ai4bharat/indic-conformer-600m-multilingual"
    _model = None

    def __init__(self):
        try:
            import torch  # noqa: F401
            import transformers  # noqa: F401
        except ImportError as e:
            raise SpeechUnavailable("IndicConformer needs torch, torchaudio and transformers "
                                    "(pip install -r requirements-indicconformer.txt)") from e

    def transcribe(self, wav16k: bytes, lang_hint: str | None) -> dict:
        import numpy as np
        import torch
        from transformers import AutoModel

        if IndicConformerSpeech._model is None:
            IndicConformerSpeech._model = AutoModel.from_pretrained(self.MODEL, trust_remote_code=True)
        with wave.open(io.BytesIO(wav16k)) as w:
            pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        lang = lang_hint if lang_hint in ("hi", "bn", "kn", "ta") else "hi"   # the model needs a language
        text = IndicConformerSpeech._model(torch.from_numpy(pcm).unsqueeze(0), lang, "ctc")
        return {"text": str(text).strip(), "lang": lang, "conf": None, "engine": self.name}

    def speak(self, text: str, lang: str) -> bytes:
        raise SpeechUnavailable("the local engine has no text-to-speech; replies are shown as text")


def get_speech() -> Speech:
    engine = (settings.SPEECH_ENGINE or "sarvam").lower()
    if engine == "indicconformer":
        return IndicConformerSpeech()
    return SarvamSpeech(settings.SARVAM_API_KEY.strip())


def status() -> dict:
    """What the UI can offer: live transcription, spoken replies, or typed text only."""
    try:
        s = get_speech()
        return {"engine": s.name, "stt": True, "tts": s.name == "sarvam", "reason": None}
    except SpeechUnavailable as e:
        return {"engine": (settings.SPEECH_ENGINE or "sarvam").lower(), "stt": False, "tts": False, "reason": str(e)}
