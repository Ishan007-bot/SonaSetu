import threading
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import text

from app import events
from app.domain import ledger
from app.models import LedgerEntry


def _issue(session, shop_id, gross=19907, purity=916, **kw):
    return ledger.append(session, shop_id, kind="ISSUE", gross_mg=gross, purity_ppt=purity, **kw)


def test_append_builds_chain(session, shop_id):
    a = _issue(session, shop_id)
    b = ledger.append(session, shop_id, kind="RETURN_PIECE", gross_mg=18500, purity_ppt=916)
    session.commit()
    assert (a.seq, b.seq) == (1, 2)
    assert a.prev_hash == ledger.GENESIS
    assert b.prev_hash == a.hash
    assert a.fine_mg == 18235
    assert len(a.hash) == 64
    assert ledger.verify(session, shop_id) == {"ok": True, "head": b.hash, "count": 2}


def test_empty_chain_verifies(session, shop_id):
    assert ledger.verify(session, shop_id) == {"ok": True, "head": ledger.GENESIS, "count": 0}


def test_chains_are_per_shop(session, shop_id, Session):
    from app.models import Shop
    other = Shop(id=uuid.uuid4(), name="Other Shop")
    session.add(other)
    session.commit()
    _issue(session, shop_id)
    first_other = _issue(session, other.id)
    session.commit()
    assert first_other.seq == 1 and first_other.prev_hash == ledger.GENESIS


def test_hash_survives_db_roundtrip_with_non_utc_time(Session, shop_id):
    ist = timezone(timedelta(hours=5, minutes=30))
    with Session() as s:
        _issue(s, shop_id, client_created_at=datetime(2026, 12, 8, 10, 15, 30, 123456, tzinfo=ist),
               purity_status="declared")
        s.commit()
    with Session() as s:          # fresh session reads values back from Postgres
        assert ledger.verify(s, shop_id)["ok"] is True


def test_rejects_unknown_kind(session, shop_id):
    with pytest.raises(ValueError):
        ledger.append(session, shop_id, kind="GIFT", gross_mg=1, purity_ppt=916)


def test_update_and_delete_are_blocked(session, shop_id):
    row = _issue(session, shop_id)
    session.commit()
    session.execute(text("UPDATE ledger_entries SET gross_mg = 1 WHERE id = :i"), {"i": row.id})
    session.execute(text("DELETE FROM ledger_entries WHERE id = :i"), {"i": row.id})
    session.commit()
    session.expire_all()
    still = session.get(LedgerEntry, row.id)
    assert still is not None and still.gross_mg == 19907
    assert ledger.verify(session, shop_id)["ok"] is True


def test_tamper_is_detected_at_the_right_seq(session, shop_id):
    for _ in range(5):
        _issue(session, shop_id)
    session.commit()
    # simulate someone with database access quietly editing entry 3
    session.execute(text("DROP RULE no_update ON ledger_entries"))
    session.execute(text("UPDATE ledger_entries SET gross_mg = gross_mg + 500 "
                         "WHERE shop_id = :s AND seq = 3"), {"s": shop_id})
    session.execute(text("CREATE RULE no_update AS ON UPDATE TO ledger_entries DO INSTEAD NOTHING"))
    session.commit()
    session.expire_all()
    assert ledger.verify(session, shop_id) == {"ok": False, "broken_at_seq": 3}


def test_concurrent_appends_never_share_a_seq(Session, shop_id):
    errors = []

    def worker():
        try:
            for _ in range(15):
                with Session() as s:
                    _issue(s, shop_id, gross=1000)
                    s.commit()
        except Exception as e:  # surfaced below
            errors.append(e)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    with Session() as s:
        result = ledger.verify(s, shop_id)
    assert result["ok"] is True and result["count"] == 60


def test_append_publishes_events(session, shop_id):
    seen = []
    handler = lambda topic, row: seen.append((topic, row.seq))  # noqa: E731
    events.subscribe("*", handler)
    try:
        _issue(session, shop_id)
        session.commit()
    finally:
        events.unsubscribe("*", handler)
    assert ("ledger.appended", 1) in seen and ("ledger.ISSUE", 1) in seen
