"""Voice notes (build.md 6.4, 7.5 voice.received; M6).

GET  /api/voice/status                   which speech engine and agent are available
POST /api/voice/notes                    audio and/or typed transcript -> transcript, numbers, intent
GET  /api/voice/notes/{id}/audio         the 16 kHz WAV that was transcribed
POST /api/voice/speak                    text -> spoken reply (WAV), when the engine has text-to-speech
GET  /api/voice/prompts                  the 20 evaluation prompts (hi, bn, kn)
POST /api/voice/samples                  a consented volunteer recording for the evaluation set
GET  /api/voice/samples                  what has been collected so far
"""
from __future__ import annotations

import csv
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.agents import registry, replay
from app.agents import voice_intent as vi
from app.config import settings
from app.db import get_session
from app.ml import speech
from app.models import Shop

router = APIRouter(prefix="/api/voice", tags=["voice"])
MAX_BYTES = 8 * 1024 * 1024
PROMPTS_FILE = Path("/srv/data/synth/voice_prompts.json")
SAMPLES_DIR = Path("/srv/data/collected/voice")
LABELS = SAMPLES_DIR / "labels.csv"
LABEL_FIELDS = ["file", "prompt_id", "lang", "expected_intent", "expected_weight_g", "expected_delay_days",
                "orders", "speaker", "recorded_at", "consent"]


def _voice_dir() -> Path:
    p = Path(settings.STORAGE_DIR) / "voice"
    p.mkdir(parents=True, exist_ok=True)
    return p


@router.get("/status")
def voice_status() -> dict:
    return {"speech": speech.status(), "agent": {"voice_intent": bool(registry.agent_id("voice_intent")),
                                                 "lyzr_key": bool(settings.LYZR_API_KEY.strip())},
            "demo_safe_mode": settings.DEMO_SAFE_MODE, "replay_recorded": replay.size("voice_intent")}


@router.post("/notes")
async def voice_note(shop_id: uuid.UUID = Form(...), audio: UploadFile | None = File(None),
                     transcript: str | None = Form(None), lang: str | None = Form(None),
                     speaker: str = Form("karigar"), karigar_id: uuid.UUID | None = Form(None),
                     order_code: str | None = Form(None), session: Session = Depends(get_session)) -> dict:
    if session.get(Shop, shop_id) is None:
        raise HTTPException(404, "shop not found")
    if lang and lang not in ("hi", "bn", "kn", "ta", "en"):
        raise HTTPException(422, "lang must be hi, bn, kn, ta or en")
    note_id = uuid.uuid4()
    stt = None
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
        (_voice_dir() / f"{note_id}.wav").write_bytes(wav)
        if not transcript:
            try:
                stt = await run_in_threadpool(lambda: speech.get_speech().transcribe(wav, lang))
            except speech.SpeechUnavailable as e:
                return {"id": str(note_id), "need_transcript": True, "reason": str(e), "seconds": round(seconds, 1),
                        "audio_url": f"/api/voice/notes/{note_id}/audio"}
            except Exception as e:  # noqa: BLE001  network or engine error: let the person type it
                return {"id": str(note_id), "need_transcript": True, "reason": f"speech engine failed: {e}",
                        "seconds": round(seconds, 1), "audio_url": f"/api/voice/notes/{note_id}/audio"}
            stt["seconds"] = round(seconds, 1)
            transcript = stt["text"]
            lang = lang or stt.get("lang")
    if not transcript or not transcript.strip():
        raise HTTPException(422, "send a voice note or a transcript")
    out = await run_in_threadpool(lambda: vi.understand(
        session, transcript=transcript.strip(), shop_id=shop_id, lang=lang, speaker=speaker,
        karigar_id=karigar_id, order_code=order_code, stt=stt))
    return {"id": str(note_id), "transcript": transcript.strip(), "stt": stt,
            "audio_url": f"/api/voice/notes/{note_id}/audio" if audio is not None else None, **out}


@router.get("/notes/{note_id}/audio")
def note_audio(note_id: uuid.UUID):
    p = _voice_dir() / f"{note_id}.wav"
    if not p.exists():
        raise HTTPException(404, "no audio for this note")
    return FileResponse(p, media_type="audio/wav")


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=600)
    lang: str = Field(pattern="^(hi|bn|kn|ta|en)$")


@router.post("/speak")
def speak(body: SpeakIn):
    try:
        audio = speech.get_speech().speak(body.text, body.lang)
    except speech.SpeechUnavailable as e:
        raise HTTPException(503, str(e)) from e
    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store"})


@router.get("/prompts")
def prompts() -> list[dict]:
    try:
        return json.loads(PROMPTS_FILE.read_text(encoding="utf-8"))
    except OSError as e:
        raise HTTPException(500, "voice_prompts.json missing") from e


@router.post("/samples")
async def add_sample(prompt_id: str = Form(...), audio: UploadFile = File(...), consent: bool = Form(...),
                     speaker: str = Form("volunteer")) -> dict:
    if not consent:
        raise HTTPException(422, "a recording is kept only with the speaker's consent")
    prompt = next((p for p in prompts() if p["id"] == prompt_id), None)
    if prompt is None:
        raise HTTPException(404, "unknown prompt")
    data = await audio.read()
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "recording too large")
    try:
        wav, seconds = speech.to_wav16k(data)
    except speech.AudioError as e:
        raise HTTPException(422, str(e)) from e
    if seconds < 1:
        raise HTTPException(422, "the recording is shorter than a second")
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{prompt_id}_{datetime.now(timezone.utc):%Y%m%dT%H%M%S}_{uuid.uuid4().hex[:6]}.wav"
    (SAMPLES_DIR / name).write_bytes(wav)
    new = not LABELS.exists()
    with LABELS.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=LABEL_FIELDS)
        if new:
            w.writeheader()
        w.writerow({"file": name, "prompt_id": prompt_id, "lang": prompt["lang"],
                    "expected_intent": prompt["expected"]["intent"],
                    "expected_weight_g": prompt["expected"].get("weight_g") or "",
                    "expected_delay_days": prompt["expected"].get("delay_days") or "",
                    "orders": json.dumps(prompt["orders"], ensure_ascii=False), "speaker": speaker[:40],
                    "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "consent": "yes"})
    os.chmod(SAMPLES_DIR / name, 0o644)
    return {"file": name, "seconds": round(seconds, 1), "collected": sample_counts()}


def sample_counts() -> dict:
    counts: dict[str, int] = {}
    if LABELS.exists():
        with LABELS.open(encoding="utf-8") as f:
            for row in csv.DictReader(f):
                counts[row["prompt_id"]] = counts.get(row["prompt_id"], 0) + 1
    return counts


@router.get("/samples")
def list_samples() -> dict:
    c = sample_counts()
    return {"by_prompt": c, "total": sum(c.values())}
