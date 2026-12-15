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


# ---------------------------------------------------------------- Order Agent (build.md 7.4), one turn at a time
class ToolCall(BaseModel):
    tool: str = Field(min_length=3, max_length=40)
    args: dict = Field(default_factory=dict)
    why: str = Field(default="", max_length=300)


class ActionNote(BaseModel):
    tool: str
    why: str = ""


class OrderFinal(BaseModel):
    summary: str = Field(min_length=1, max_length=600)
    actions: list[ActionNote] = Field(default_factory=list)
    next_check_hours: int = Field(default=24, ge=0, le=24 * 30)
    needs_human: bool = False


class OrderTurn(BaseModel):
    """Either ask for tools (at most 4 per turn) or finish. The loop in order_agent.py runs the tools."""
    tool_calls: list[ToolCall] = Field(default_factory=list, max_length=4)
    final: OrderFinal | None = None

    def model_post_init(self, _ctx) -> None:
        if not self.tool_calls and self.final is None:
            raise ValueError("give tool_calls or final")


# ---------------------------------------------------------------- Wastage Explainer (build.md 7.4; M9)
class WastageExplanation(BaseModel):
    explanation: str = Field(min_length=10, max_length=700)
    next_step: str = Field(min_length=5, max_length=300)
    tone_check: Literal["neutral"]


# ---------------------------------------------------------------- Slip Reader (build.md 7.4; M10)
class SlipFields(BaseModel):
    """What a refiner's slip says. Digits copied as printed; nothing computed. period_* are additions to the
    build.md schema: most lot slips print the work period, and the allocation needs it."""
    refiner_name: str | None = None
    lot_no: str | None = None
    date: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    gross_weight_g: float | None = Field(default=None, ge=0, le=100_000)
    fineness_ppt: float | None = Field(default=None, ge=0, le=1000)
    fine_weight_g: float | None = Field(default=None, ge=0, le=100_000)
    customer_name: str | None = None
    period_start: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    period_end: str | None = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")


class SettlementReason(BaseModel):
    code: str
    jeweller: str
    karigar: str


class SettlementReasons(BaseModel):
    """Settlement Agent (build.md 7.4): one plain reason per line for each party, and a spoken summary."""
    reasons: list[SettlementReason]
    summary_karigar_voice: str


class ComplianceIssue(BaseModel):
    field: str
    problem: str
    rule: str


class ComplianceCheck(BaseModel):
    """Compliance Agent (build.md 7.4): missing or inconsistent challan fields and reminders, each citing a rule."""
    ok: bool
    issues: list[ComplianceIssue]
    reminders: list[str]
