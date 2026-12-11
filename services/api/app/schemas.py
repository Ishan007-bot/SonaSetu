import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

PROCESSES = ("casting", "filigree", "stone_setting", "chain")   # build.md section 10
Process = Literal["casting", "filigree", "stone_setting", "chain"]
OrderStatus = Literal["draft", "issued", "in_progress", "returned",
                      "reconciled", "settled", "disputed", "cancelled"]


# ---------- orders ----------

class OrderIn(BaseModel):
    shop_id: uuid.UUID
    karigar_id: uuid.UUID
    process: Process
    design: str | None = None
    pieces: int = Field(default=1, ge=1)
    occasion_date: date | None = None
    due_date: date | None = None
    code: str | None = Field(default=None, pattern=r"^[A-Z]-\d{3,6}$",
                             description="Leave empty to auto-number (A-1001, A-1002, ...)")

    @model_validator(mode="after")
    def due_before_occasion(self):
        if self.due_date and self.occasion_date and self.due_date > self.occasion_date:
            raise ValueError("due_date must be on or before occasion_date")
        return self


class OrderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    code: str
    shop_id: uuid.UUID
    karigar_id: uuid.UUID
    process: str
    design: str | None
    pieces: int | None
    occasion_date: date | None
    due_date: date | None
    status: str
    qr_token: str
    synthetic: bool
    created_at: datetime | None


class StatusIn(BaseModel):
    status: OrderStatus


class BalanceOut(BaseModel):
    """All weights in fine mg; *_ppt are parts per thousand of issued (65 = 6.5%)."""
    issued: int
    piece: int
    scrap: int
    recovered: int
    observed_loss: int
    unexplained: int
    wastage_ppt: int
    unexplained_ppt: int


# ---------- terms ----------

class TermsIn(BaseModel):
    shop_id: uuid.UUID
    karigar_id: uuid.UUID
    process: Process
    wastage_allowance_ppt: int = Field(ge=0, le=300)
    labour_rate_paise_per_g: int | None = Field(default=None, ge=0)
    labour_rate_paise_per_piece: int | None = Field(default=None, ge=0)
    sweepings_owner: Literal["karigar", "jeweller", "split"]
    sweepings_split_karigar_pct: int | None = Field(default=None, ge=0, le=100)
    agreed_at: datetime | None = None
    agreed_voice_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def consistent(self):
        if (self.labour_rate_paise_per_g is None) == (self.labour_rate_paise_per_piece is None):
            raise ValueError("give exactly one of labour_rate_paise_per_g or labour_rate_paise_per_piece")
        if (self.sweepings_owner == "split") != (self.sweepings_split_karigar_pct is not None):
            raise ValueError("sweepings_split_karigar_pct is required for 'split' and only for 'split'")
        return self


class TermsOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    shop_id: uuid.UUID
    karigar_id: uuid.UUID
    process: str
    wastage_allowance_ppt: int
    labour_rate_paise_per_g: int | None
    labour_rate_paise_per_piece: int | None
    sweepings_owner: str
    sweepings_split_karigar_pct: int | None
    agreed_at: datetime | None
    agreed_voice_id: uuid.UUID | None
    synthetic: bool


class OrderDetailOut(OrderOut):
    terms: TermsOut | None
    balance: BalanceOut
    ledger_entry_count: int


# ---------- ledger / control room ----------


class LedgerEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    shop_id: uuid.UUID
    seq: int
    order_id: uuid.UUID | None
    kind: str
    gross_mg: int
    purity_ppt: int
    fine_mg: int
    purity_status: str | None
    photo_id: uuid.UUID | None
    ref_id: uuid.UUID | None
    client_created_at: datetime | None
    created_at: datetime | None
    prev_hash: str
    hash: str


class VerifyOut(BaseModel):
    ok: bool
    head: str | None = None
    count: int | None = None
    broken_at_seq: int | None = None


class TamperIn(BaseModel):
    shop_id: uuid.UUID
    seq: int
    delta_mg: int = Field(default=500, description="Grams quietly added to the entry, in mg")


class RestoreIn(BaseModel):
    shop_id: uuid.UUID
    seq: int


class TamperOut(BaseModel):
    seq: int
    gross_mg_before: int
    gross_mg_after: int
    verify: VerifyOut
