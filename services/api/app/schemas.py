import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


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
