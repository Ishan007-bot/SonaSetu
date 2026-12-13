"""Append-only gold ledger with a per-shop SHA-256 hash chain (build.md section 5.2).

hash_n = SHA256(hash_{n-1} || canonical_json(entry_n))
"""
import hashlib
import json
import uuid
from datetime import datetime, timezone

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app import events
from app.domain.units import fine_mg
from app.models import LedgerEntry

GENESIS = "0" * 64
KINDS = {"ISSUE", "RETURN_PIECE", "RETURN_SCRAP", "RECOVERY_ALLOC", "ADJUSTMENT"}
PURITY_STATUSES = {"declared", "verified"}
HASHED_FIELDS = ("shop_id", "seq", "order_id", "kind", "gross_mg", "purity_ppt", "fine_mg",
                 "purity_status", "photo_id", "ref_id", "client_created_at")


def _norm(value):
    """Make values serialise identically before insert and after reading back from Postgres."""
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, datetime):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc).isoformat(timespec="microseconds")
    return value


def canonical(entry: dict) -> bytes:
    keep = {k: _norm(entry.get(k)) for k in HASHED_FIELDS}
    return json.dumps(keep, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def compute_hash(prev_hash: str, entry: dict) -> str:
    return hashlib.sha256(prev_hash.encode() + canonical(entry)).hexdigest()


def append(session: Session, shop_id: uuid.UUID, *, kind: str, gross_mg: int, purity_ppt: int,
           purity_status: str = "declared", order_id: uuid.UUID | None = None,
           photo_id: uuid.UUID | None = None, ref_id: uuid.UUID | None = None,
           client_created_at: datetime | None = None, synthetic: bool = False,
           client_uuid: uuid.UUID | None = None) -> LedgerEntry:
    """Append one entry to the shop's chain. The caller commits."""
    if kind not in KINDS:
        raise ValueError(f"unknown kind {kind!r}")
    if purity_status not in PURITY_STATUSES:
        raise ValueError(f"unknown purity_status {purity_status!r}")
    if client_created_at is not None and client_created_at.tzinfo is None:
        client_created_at = client_created_at.replace(tzinfo=timezone.utc)

    # Serialise writers per shop so two appends can never take the same seq.
    session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:s))"), {"s": str(shop_id)})
    last = session.execute(
        text("SELECT seq, hash FROM ledger_entries WHERE shop_id = :s ORDER BY seq DESC LIMIT 1"),
        {"s": shop_id},
    ).first()
    seq, prev = (last.seq + 1, last.hash) if last else (1, GENESIS)

    entry = {
        "shop_id": shop_id, "seq": seq, "order_id": order_id, "kind": kind,
        "gross_mg": gross_mg, "purity_ppt": purity_ppt,
        "fine_mg": fine_mg(gross_mg, purity_ppt), "purity_status": purity_status,
        "photo_id": photo_id, "ref_id": ref_id, "client_created_at": client_created_at,
    }
    row = LedgerEntry(**entry, prev_hash=prev, hash=compute_hash(prev, entry), synthetic=synthetic,
                      client_uuid=client_uuid)
    session.add(row)
    session.flush()
    events.publish("ledger.appended", row)
    events.publish(f"ledger.{kind}", row)
    events.publish_after_commit(session, "ledger.committed", {
        "shop_id": str(shop_id), "seq": seq, "kind": kind, "order_id": str(order_id) if order_id else None,
        "gross_mg": gross_mg, "purity_ppt": purity_ppt, "fine_mg": row.fine_mg,
        "hash": row.hash, "prev_hash": prev, "id": row.id})
    return row


def entries(session: Session, shop_id: uuid.UUID) -> list[LedgerEntry]:
    stmt = select(LedgerEntry).where(LedgerEntry.shop_id == shop_id).order_by(LedgerEntry.seq)
    return list(session.scalars(stmt))


def verify(session: Session, shop_id: uuid.UUID) -> dict:
    """Walk the chain. Returns {"ok": True, "head", "count"} or {"ok": False, "broken_at_seq"}."""
    prev, count = GENESIS, 0
    for expected_seq, row in enumerate(entries(session, shop_id), start=1):
        if (row.seq != expected_seq or row.prev_hash != prev
                or row.hash != compute_hash(prev, row.as_dict())):
            return {"ok": False, "broken_at_seq": row.seq}
        prev, count = row.hash, count + 1
    return {"ok": True, "head": prev, "count": count}
