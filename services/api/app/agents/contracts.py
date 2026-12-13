"""Pydantic output contracts per agent (build.md 7.4). An answer that does not validate is retried once."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

VoiceIntentName = Literal["confirm_weight", "dispute_weight", "report_progress", "report_delay", "ask_payment",
                          "approve_settlement", "reject_settlement", "declare_offplatform_work", "other"]
INTENTS: tuple[str, ...] = VoiceIntentName.__args__  # type: ignore[attr-defined]


class VoiceIntent(BaseModel):
    intent: VoiceIntentName
    order_code: str | None = None
    weight_g: float | None = None
    delay_days: int | None = Field(default=None, ge=0, le=365)
    language: Literal["hi", "bn", "kn", "ta", "en"] = "hi"
    confidence: float = Field(ge=0, le=1)
    reply_text: str = Field(min_length=1, max_length=400)
