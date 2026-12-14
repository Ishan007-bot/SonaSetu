"""Work Passport (build.md 5.9; M12): a karigar's work record, signed, shared only as far as they consent.

summary   orders completed, on-time %, median wastage vs the process median, months active, shops (count only),
          from the ledger across every shop the karigar works for
consent   three switches the karigar controls (volume, on-time, wastage); a field is in the payload only if on
share     payload (with the share token, audience, issue and expiry times) -> canonical JSON -> Ed25519 signature
verify    /api/verify/{token} returns the exact signed text and the signature; the browser checks it against the
          public key at /.well-known/sonasetu-passport-key, so the page proves what it shows
The signing seed is PASSPORT_SIGNING_KEY_B64 (scripts/genkey.py). Numbers in the payload are integers or strings,
so the JSON is the same in every language that reads it.
"""
from __future__ import annotations

import base64
import json
import secrets
import statistics
import uuid
from datetime import datetime, timedelta, timezone

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Karigar, PassportConsent, PassportShare, User

ISSUER = "SonaSetu (Tech4Bharat demo)"
DONE = ("returned", "reconciled", "settled")
FIELDS = {"share_volume": ("orders_completed", "months_active", "shops_worked_with"),
          "share_ontime": ("on_time_pct", "orders_with_due_date"),
          "share_wastage": ("process", "median_wastage_pct", "process_median_wastage_pct")}
DEFAULT_DAYS = 7


class KeyMissing(RuntimeError):
    pass


def _b64u(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _key() -> Ed25519PrivateKey:
    seed = settings.PASSPORT_SIGNING_KEY_B64
    if not seed:
        raise KeyMissing("PASSPORT_SIGNING_KEY_B64 is not set: run python scripts/genkey.py")
    return Ed25519PrivateKey.from_private_bytes(base64.b64decode(seed))


def public_key() -> dict:
    raw = _key().public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return {"alg": "Ed25519", "issuer": ISSUER, "public_key": _b64u(raw), "encoding": "base64url, raw 32 bytes",
            "signs": "the UTF-8 bytes of payload_text exactly as served by /api/verify/{token}"}


def canonical(payload: dict) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sign(text_: str) -> str:
    return _b64u(_key().sign(text_.encode("utf-8")))


def verify(text_: str, signature: str) -> bool:
    try:
        pub = Ed25519PublicKey.from_public_bytes(_key().public_key().public_bytes(Encoding.Raw, PublicFormat.Raw))
        pub.verify(base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4)), text_.encode("utf-8"))
        return True
    except Exception:  # noqa: BLE001 - any failure is "not valid"
        return False


def _orders(session: Session, karigar_id=None) -> list[dict]:
    """Completed orders with their fine-gold balance (all karigars when karigar_id is None, for process medians)."""
    rows = session.execute(text("""
      SELECT o.id, o.karigar_id, o.process, o.shop_id, o.due_date,
             SUM(l.fine_mg) FILTER (WHERE l.kind = 'ISSUE') AS issued,
             COALESCE(SUM(l.fine_mg) FILTER (WHERE l.kind = 'RETURN_PIECE'), 0) AS piece,
             COALESCE(SUM(l.fine_mg) FILTER (WHERE l.kind = 'RETURN_SCRAP'), 0) AS scrap,
             MIN(COALESCE(l.client_created_at, l.created_at)) FILTER (WHERE l.kind = 'ISSUE') AS first_issue,
             MAX((COALESCE(l.client_created_at, l.created_at) AT TIME ZONE 'Asia/Kolkata')::date)
                 FILTER (WHERE l.kind = 'RETURN_PIECE') AS returned_on
      FROM orders o JOIN ledger_entries l ON l.order_id = o.id
      WHERE o.status IN ('returned', 'reconciled', 'settled') AND (CAST(:k AS uuid) IS NULL OR o.karigar_id = CAST(:k AS uuid))
      GROUP BY o.id"""), {"k": str(karigar_id) if karigar_id else None}).mappings()
    out = []
    for r in rows:
        if not r["issued"]:
            continue
        loss = r["issued"] - r["piece"] - r["scrap"]
        out.append({**r, "wastage_ppt": round(1000 * loss / r["issued"])})
    return out


def _pct(ppt: float) -> str:
    return f"{ppt / 10:.1f}"


def summary(session: Session, karigar_id) -> dict:
    mine = _orders(session, karigar_id)
    if not mine:
        return {"orders_completed": 0, "months_active": 0, "shops_worked_with": 0, "on_time_pct": None,
                "orders_with_due_date": 0, "process": None, "median_wastage_pct": None, "process_median_wastage_pct": None}
    by_process: dict[str, int] = {}
    for o in mine:
        by_process[o["process"]] = by_process.get(o["process"], 0) + 1
    process = max(by_process, key=by_process.get)
    due = [o for o in mine if o["due_date"] and o["returned_on"]]
    first = min(o["first_issue"] for o in mine if o["first_issue"])
    months = max(1, round((datetime.now(timezone.utc) - first).days / 30.44)) if first else 0
    all_process = [o["wastage_ppt"] for o in _orders(session) if o["process"] == process]
    return {
        "orders_completed": len(mine), "months_active": months, "shops_worked_with": len({o["shop_id"] for o in mine}),
        "on_time_pct": round(100 * sum(o["returned_on"] <= o["due_date"] for o in due) / len(due)) if due else None,
        "orders_with_due_date": len(due), "process": process,
        "median_wastage_pct": _pct(statistics.median(o["wastage_ppt"] for o in mine if o["process"] == process)),
        "process_median_wastage_pct": _pct(statistics.median(all_process)) if all_process else None,
    }


def consent(session: Session, karigar_id) -> PassportConsent:
    c = session.get(PassportConsent, karigar_id)
    if c is None:                                         # nothing shared until the karigar says so
        c = PassportConsent(karigar_id=karigar_id, share_volume=False, share_ontime=False, share_wastage=False,
                            updated_at=datetime.now(timezone.utc))
        session.add(c)
        session.flush()
    return c


def set_consent(session: Session, karigar_id, **switches: bool) -> PassportConsent:
    c = consent(session, karigar_id)
    for k, v in switches.items():
        if k in FIELDS and v is not None:
            setattr(c, k, bool(v))
    c.updated_at = datetime.now(timezone.utc)
    session.commit()
    return c


def karigar_identity(session: Session, karigar_id) -> dict:
    k = session.get(Karigar, karigar_id)
    if k is None:
        raise LookupError("karigar not found")
    u = session.get(User, k.user_id) if k.user_id else None
    name = (u.name if u and u.name else "Karigar")
    return {"name": name.replace(" (demo)", "").replace(" (e2e)", ""), "skills": k.skills or [],
            "synthetic": "(demo)" in name or "(e2e)" in name or bool(getattr(k, "synthetic", False))}


def share(session: Session, karigar_id, *, audience: str = "lender", days: int = DEFAULT_DAYS) -> PassportShare:
    c = consent(session, karigar_id)
    s = summary(session, karigar_id)
    ident = karigar_identity(session, karigar_id)
    token = secrets.token_urlsafe(12)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    fields = {f: s[f] for sw, fs in FIELDS.items() if getattr(c, sw) for f in fs}
    payload = {"v": 1, "type": "sonasetu.work_passport", "issuer": ISSUER, "token": token,
               "karigar": {"id": str(karigar_id), **ident}, "audience": audience[:60],
               "issued_at": now.isoformat(), "expires_at": (now + timedelta(days=days)).isoformat(),
               "consented": sorted(sw.removeprefix("share_") for sw in FIELDS if getattr(c, sw)), "summary": fields}
    sh = PassportShare(token=token, karigar_id=karigar_id, audience=payload["audience"],
                       expires_at=now + timedelta(days=days), payload=payload, signature=sign(canonical(payload)))
    session.add(sh)
    session.commit()
    return sh


def served(sh: PassportShare) -> dict:
    text_ = canonical(sh.payload)
    expired = sh.expires_at is not None and sh.expires_at < datetime.now(timezone.utc)
    return {"token": sh.token, "payload_text": text_, "signature": sh.signature, "alg": "Ed25519",
            "key_url": "/.well-known/sonasetu-passport-key", "expired": expired}


def new_karigar_uuid(v) -> uuid.UUID:
    return v if isinstance(v, uuid.UUID) else uuid.UUID(str(v))
