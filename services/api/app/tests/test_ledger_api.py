"""API tests for the ledger view and the Control Room tamper/restore demo."""
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db import get_session
from app.domain import ledger
from app.main import app

ADMIN = {"X-Admin-Key": "test-admin-key"}


@pytest.fixture
def client(Session, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_KEY", "test-admin-key")

    def override():
        with Session() as s:
            yield s

    app.dependency_overrides[get_session] = override
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def chain(Session, shop_id):
    with Session() as s:
        for gross in (19907, 18500, 400, 1200):
            ledger.append(s, shop_id, kind="ISSUE", gross_mg=gross, purity_ppt=916)
        s.commit()
    return shop_id


def test_entries_and_verify(client, chain):
    rows = client.get(f"/api/ledger/{chain}/entries").json()
    assert [r["seq"] for r in rows] == [1, 2, 3, 4]
    assert rows[0]["fine_mg"] == 18235
    v = client.get(f"/api/ledger/{chain}/verify").json()
    assert v["ok"] is True and v["count"] == 4


def test_tamper_shows_broken_seq_then_restore_fixes_it(client, chain):
    r = client.post("/api/control-room/tamper", json={"shop_id": str(chain), "seq": 2}, headers=ADMIN)
    assert r.status_code == 200
    body = r.json()
    assert body["gross_mg_before"] == 18500 and body["gross_mg_after"] == 19000
    assert body["verify"] == {"ok": False, "head": None, "count": None, "broken_at_seq": 2}
    assert client.get(f"/api/ledger/{chain}/verify").json()["broken_at_seq"] == 2

    r = client.post("/api/control-room/restore", json={"shop_id": str(chain), "seq": 2}, headers=ADMIN)
    assert r.status_code == 200
    assert r.json()["gross_mg_after"] == 18500
    assert r.json()["verify"]["ok"] is True


def test_append_only_rule_is_back_after_tamper(client, chain, Session):
    client.post("/api/control-room/tamper", json={"shop_id": str(chain), "seq": 1}, headers=ADMIN)
    from sqlalchemy import text
    with Session() as s:
        n = s.execute(text("SELECT count(*) FROM pg_rules WHERE tablename = 'ledger_entries'")).scalar()
    assert n == 2


def test_tamper_needs_admin_key(client, chain):
    r = client.post("/api/control-room/tamper", json={"shop_id": str(chain), "seq": 1})
    assert r.status_code == 403
    r = client.post("/api/control-room/tamper", json={"shop_id": str(chain), "seq": 1},
                    headers={"X-Admin-Key": "wrong"})
    assert r.status_code == 403


def test_tamper_disabled_when_no_admin_key_configured(client, chain, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_KEY", "")
    r = client.post("/api/control-room/tamper", json={"shop_id": str(chain), "seq": 1}, headers=ADMIN)
    assert r.status_code == 403


def test_unknown_entry_is_404(client, chain):
    r = client.post("/api/control-room/tamper", json={"shop_id": str(chain), "seq": 99}, headers=ADMIN)
    assert r.status_code == 404
