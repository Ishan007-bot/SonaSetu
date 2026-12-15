"""ORM models mirroring alembic/versions/0001_initial.py (build.md section 4).

The migration is the source of truth for the schema; these classes only map it.
"""
import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import BigInteger, ForeignKey, Numeric, String, Text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


def _pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class Shop(Base):
    __tablename__ = "shops"
    id: Mapped[uuid.UUID] = _pk()
    synthetic: Mapped[bool] = mapped_column(default=False, server_default="false")
    name: Mapped[str]
    gstin: Mapped[str | None]
    address: Mapped[str | None]
    state_code: Mapped[str | None]
    language: Mapped[str | None] = mapped_column(default="kn")
    created_at: Mapped[datetime | None] = mapped_column(server_default="now()")


class User(Base):
    __tablename__ = "users"
    id: Mapped[uuid.UUID] = _pk()
    synthetic: Mapped[bool] = mapped_column(default=False, server_default="false")
    shop_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("shops.id"))
    role: Mapped[str | None]
    name: Mapped[str | None]
    phone: Mapped[str | None] = mapped_column(unique=True)
    language: Mapped[str | None] = mapped_column(default="hi")


class Karigar(Base):
    __tablename__ = "karigars"
    id: Mapped[uuid.UUID] = _pk()
    synthetic: Mapped[bool] = mapped_column(default=False, server_default="false")
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    workshop_address: Mapped[str | None]
    upi_id: Mapped[str | None]
    gstin: Mapped[str | None]
    skills: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    languages: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    state_code: Mapped[str | None]


class Terms(Base):
    __tablename__ = "terms"
    id: Mapped[uuid.UUID] = _pk()
    synthetic: Mapped[bool] = mapped_column(default=False, server_default="false")
    shop_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("shops.id"))
    karigar_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("karigars.id"))
    process: Mapped[str | None]
    wastage_allowance_ppt: Mapped[int | None]
    labour_rate_paise_per_g: Mapped[int | None]
    labour_rate_paise_per_piece: Mapped[int | None]
    sweepings_owner: Mapped[str | None]
    sweepings_split_karigar_pct: Mapped[int | None]
    agreed_at: Mapped[datetime | None]
    agreed_voice_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[uuid.UUID] = _pk()
    synthetic: Mapped[bool] = mapped_column(default=False, server_default="false")
    code: Mapped[str | None] = mapped_column(unique=True)
    shop_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("shops.id"))
    karigar_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("karigars.id"))
    process: Mapped[str | None]
    design: Mapped[str | None]
    pieces: Mapped[int | None]
    occasion_date: Mapped[date | None]
    due_date: Mapped[date | None]
    status: Mapped[str | None]
    qr_token: Mapped[str | None] = mapped_column(unique=True)
    created_at: Mapped[datetime | None] = mapped_column(server_default="now()")


class Photo(Base):
    __tablename__ = "photos"
    id: Mapped[uuid.UUID] = _pk()
    sha256: Mapped[str | None]
    phash: Mapped[int | None] = mapped_column(BigInteger)
    device_id: Mapped[str | None]
    captured_at: Mapped[datetime | None]
    qr_token_seen: Mapped[str | None]
    reader_a: Mapped[str | None]
    reader_b: Mapped[str | None]
    agreed: Mapped[bool | None]
    final_reading_mg: Mapped[int | None]
    manual_override: Mapped[bool | None] = mapped_column(default=False)
    flags: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    path: Mapped[str | None]


class LedgerEntry(Base):
    __tablename__ = "ledger_entries"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    shop_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("shops.id"))
    seq: Mapped[int]
    order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("orders.id"))
    kind: Mapped[str]
    gross_mg: Mapped[int]
    purity_ppt: Mapped[int]
    fine_mg: Mapped[int]
    purity_status: Mapped[str | None]
    photo_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("photos.id"))
    ref_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    client_created_at: Mapped[datetime | None]
    created_at: Mapped[datetime | None] = mapped_column(server_default="now()")
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))
    synthetic: Mapped[bool] = mapped_column(default=False, server_default="false")  # not hashed
    client_uuid: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), unique=True)  # not hashed

    def as_dict(self) -> dict:
        return {
            "shop_id": self.shop_id, "seq": self.seq, "order_id": self.order_id,
            "kind": self.kind, "gross_mg": self.gross_mg, "purity_ppt": self.purity_ppt,
            "fine_mg": self.fine_mg, "purity_status": self.purity_status,
            "photo_id": self.photo_id, "ref_id": self.ref_id,
            "client_created_at": self.client_created_at,
        }


class Confirmation(Base):
    __tablename__ = "confirmations"
    id: Mapped[uuid.UUID] = _pk()
    ledger_entry_id: Mapped[int | None] = mapped_column(ForeignKey("ledger_entries.id"))
    party: Mapped[str | None]
    channel: Mapped[str | None]
    audio_path: Mapped[str | None]
    transcript: Mapped[str | None]
    language: Mapped[str | None]
    intent: Mapped[dict | None] = mapped_column(JSONB)
    status: Mapped[str | None]
    at: Mapped[datetime | None]
    message_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("messages.id"))
    karigar_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("karigars.id"))


class RefinerLot(Base):
    __tablename__ = "refiner_lots"
    id: Mapped[uuid.UUID] = _pk()
    karigar_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("karigars.id"))
    refiner_name: Mapped[str | None]
    lot_no: Mapped[str | None]
    period_start: Mapped[date | None]
    period_end: Mapped[date | None]
    dust_gross_mg: Mapped[int | None]
    recovered_fine_mg: Mapped[int | None]
    slip_photo_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("photos.id"))
    declared_off_platform_fine_mg: Mapped[int | None] = mapped_column(default=0)
    fields: Mapped[dict | None] = mapped_column(JSONB)
    confirmed: Mapped[bool | None]
    slip_date: Mapped[date | None]
    fineness_ppt: Mapped[float | None]
    created_at: Mapped[datetime | None] = mapped_column(server_default="now()")
    client_uuid: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), unique=True)
    synthetic: Mapped[bool] = mapped_column(default=False, server_default="false")


class Allocation(Base):
    __tablename__ = "allocations"
    id: Mapped[uuid.UUID] = _pk()
    lot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("refiner_lots.id"))
    order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    fine_mg: Mapped[int | None]
    unattributed: Mapped[bool | None] = mapped_column(default=False)
    shop_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("shops.id"))
    ledger_entry_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("ledger_entries.id"))
    weight: Mapped[int | None] = mapped_column(BigInteger)
    cap_mg: Mapped[int | None]
    unexplained_before_mg: Mapped[int | None]


class WastageParams(Base):
    __tablename__ = "wastage_params"
    karigar_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    process: Mapped[str] = mapped_column(primary_key=True)
    mu_logit: Mapped[float | None]
    var_logit: Mapped[float | None]
    n: Mapped[int | None]
    p05_ppt: Mapped[int | None]
    p50_ppt: Mapped[int | None]
    p95_ppt: Mapped[int | None]
    fitted_at: Mapped[datetime | None]
    sigma_logit: Mapped[float | None]
    source: Mapped[str | None]


class Challan(Base):
    __tablename__ = "challans"
    id: Mapped[uuid.UUID] = _pk()
    shop_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    number: Mapped[str | None]
    date: Mapped[date | None]
    direction: Mapped[str | None]
    hsn: Mapped[str | None]
    description: Mapped[str | None]
    qty_g: Mapped[Decimal | None] = mapped_column(Numeric(10, 3))
    value_paise: Mapped[int | None] = mapped_column(BigInteger)
    pdf_path: Mapped[str | None]
    payload: Mapped[dict | None] = mapped_column(JSONB)
    ledger_entry_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("ledger_entries.id"), unique=True)
    created_at: Mapped[datetime | None] = mapped_column(server_default="now()")


class Settlement(Base):
    __tablename__ = "settlements"
    id: Mapped[uuid.UUID] = _pk()
    order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    lines: Mapped[list | None] = mapped_column(JSONB)
    total_paise: Mapped[int | None] = mapped_column(BigInteger)
    status: Mapped[str | None]
    upi_ref: Mapped[str | None]
    drafted_by: Mapped[str | None]
    created_at: Mapped[datetime | None] = mapped_column(server_default="now()")
    shop_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("shops.id"))
    reasons: Mapped[list | None] = mapped_column(JSONB)
    karigar_summary: Mapped[str | None]
    run_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    paid_at: Mapped[datetime | None]


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[uuid.UUID] = _pk()
    subject_type: Mapped[str | None]
    subject_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    party: Mapped[str | None]
    decision: Mapped[str | None]
    channel: Mapped[str | None]
    evidence: Mapped[dict | None] = mapped_column(JSONB)
    at: Mapped[datetime | None]


class AgentRun(Base):
    __tablename__ = "agent_runs"
    id: Mapped[uuid.UUID] = _pk()
    agent: Mapped[str | None]
    trigger: Mapped[str | None]
    order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    lyzr_session_id: Mapped[str | None]
    input: Mapped[dict | None] = mapped_column(JSONB)
    output: Mapped[dict | None] = mapped_column(JSONB)
    mode: Mapped[str | None]
    latency_ms: Mapped[int | None]
    ok: Mapped[bool | None]
    started_at: Mapped[datetime | None] = mapped_column(server_default="now()")
    shop_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("shops.id"))
    status: Mapped[str | None] = mapped_column(default="done")
    finished_at: Mapped[datetime | None]


class AgentStep(Base):
    __tablename__ = "agent_steps"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_runs.id"))
    tool: Mapped[str | None]
    args: Mapped[dict | None] = mapped_column(JSONB)
    result: Mapped[dict | None] = mapped_column(JSONB)
    at: Mapped[datetime | None] = mapped_column(server_default="now()")
    mode: Mapped[str | None]
    ok: Mapped[bool | None]


class Followup(Base):
    __tablename__ = "followups"
    id: Mapped[uuid.UUID] = _pk()
    order_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    due_at: Mapped[datetime | None]
    purpose: Mapped[str | None]
    done: Mapped[bool | None] = mapped_column(default=False)
    run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_runs.id"))
    created_at: Mapped[datetime | None] = mapped_column(server_default="now()")


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[uuid.UUID] = _pk()
    shop_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("shops.id"))
    order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("orders.id"))
    karigar_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("karigars.id"))
    run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_runs.id"))
    to_party: Mapped[str | None]
    channel: Mapped[str | None] = mapped_column(default="sim")
    language: Mapped[str | None]
    template: Mapped[str | None]
    text: Mapped[str | None]
    voice: Mapped[bool | None] = mapped_column(default=True)
    status: Mapped[str | None] = mapped_column(default="queued")
    created_at: Mapped[datetime | None] = mapped_column(server_default="now()")
    direction: Mapped[str | None] = mapped_column(default="out")
    audio_path: Mapped[str | None]
    transcript: Mapped[str | None]
    heard_by: Mapped[str | None]
    meta: Mapped[dict | None] = mapped_column(JSONB)
    delivered_at: Mapped[datetime | None]


class Proposal(Base):
    __tablename__ = "proposals"
    id: Mapped[uuid.UUID] = _pk()
    shop_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("shops.id"))
    order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("orders.id"))
    run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_runs.id"))
    kind: Mapped[str | None]
    payload: Mapped[dict | None] = mapped_column(JSONB)
    reason: Mapped[str | None]
    status: Mapped[str | None] = mapped_column(default="pending")
    created_at: Mapped[datetime | None] = mapped_column(server_default="now()")
    decided_at: Mapped[datetime | None]


class Handoff(Base):
    __tablename__ = "handoffs"
    id: Mapped[uuid.UUID] = _pk()
    shop_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("shops.id"))
    order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("orders.id"))
    run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("agent_runs.id"))
    reason: Mapped[str | None]
    status: Mapped[str | None] = mapped_column(default="open")
    created_at: Mapped[datetime | None] = mapped_column(server_default="now()")


class PassportConsent(Base):
    __tablename__ = "passport_consents"
    karigar_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True)
    share_wastage: Mapped[bool | None]
    share_ontime: Mapped[bool | None]
    share_volume: Mapped[bool | None]
    updated_at: Mapped[datetime | None]


class PassportShare(Base):
    __tablename__ = "passport_shares"
    token: Mapped[str] = mapped_column(primary_key=True)
    karigar_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    audience: Mapped[str | None]
    expires_at: Mapped[datetime | None]
    payload: Mapped[dict | None] = mapped_column(JSONB)
    signature: Mapped[str | None]
