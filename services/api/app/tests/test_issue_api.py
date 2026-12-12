"""M4: issuing gold from the phone, including offline retries (idempotent on client_uuid)."""
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

from app.domain import ledger
from app.models import Photo, Terms


def _draft(api, shop_id, karigar_id, **kw):
    body = {"shop_id": str(shop_id), "karigar_id": str(karigar_id), "process": "filigree", **kw}
    r = api.post("/api/orders", json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _issue(api, order, **kw):
    body = {"client_uuid": str(uuid.uuid4()), "client_created_at": "2026-12-12T10:30:00+05:30",
            "gross_mg": 19907, "purity_ppt": 916, "qr_token_seen": order["qr_token"], **kw}
    return api.post(f"/api/orders/{order['code']}/issue", json=body), body


def test_issue_seals_entry_and_moves_order(api, session, shop_id, karigar_id):
    o = _draft(api, shop_id, karigar_id)
    r, body = _issue(api, o)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "issued" and out["duplicate"] is False
    e = out["entry"]
    assert e["kind"] == "ISSUE" and e["seq"] == 1 and e["fine_mg"] == 18235
    assert e["purity_status"] == "declared" and e["client_uuid"] == body["client_uuid"]
    assert out["flags"] == ["no_photo"]
    assert ledger.verify(session, shop_id) == {"ok": True, "head": e["hash"], "count": 1}


def test_retried_sync_appends_once(api, session, shop_id, karigar_id):
    o = _draft(api, shop_id, karigar_id)
    r1, body = _issue(api, o)
    r2 = api.post(f"/api/orders/{o['code']}/issue", json=body)
    assert r2.status_code == 200 and r2.json()["duplicate"] is True
    assert r2.json()["entry"]["hash"] == r1.json()["entry"]["hash"]
    assert ledger.verify(session, shop_id)["count"] == 1


def test_parallel_retries_append_once(api, session, shop_id, karigar_id):
    o = _draft(api, shop_id, karigar_id)
    body = {"client_uuid": str(uuid.uuid4()), "client_created_at": "2026-12-12T10:30:00+05:30",
            "gross_mg": 5000, "purity_ppt": 916}
    with ThreadPoolExecutor(4) as ex:
        rs = list(ex.map(lambda _: api.post(f"/api/orders/{o['code']}/issue", json=body), range(4)))
    assert all(r.status_code == 200 for r in rs), [r.text for r in rs]
    assert sum(not r.json()["duplicate"] for r in rs) == 1
    assert ledger.verify(session, shop_id)["count"] == 1


def test_only_a_draft_can_be_issued(api, shop_id, karigar_id):
    o = _draft(api, shop_id, karigar_id)
    _issue(api, o)
    r, _ = _issue(api, o)                         # a different client_uuid: a second issue
    assert r.status_code == 409


def test_client_uuid_cannot_be_reused_for_another_order(api, shop_id, karigar_id):
    a, b = _draft(api, shop_id, karigar_id), _draft(api, shop_id, karigar_id)
    _, body = _issue(api, a)
    r = api.post(f"/api/orders/{b['code']}/issue", json=body)
    assert r.status_code == 409


def test_qr_and_reading_checks_flag_but_do_not_block(api, Session, shop_id, karigar_id):
    pid = uuid.uuid4()
    with Session() as s:
        s.add(Photo(id=pid, agreed=True, final_reading_mg=19907, flags=[]))
        s.commit()
    o = _draft(api, shop_id, karigar_id)
    r, _ = _issue(api, o, photo_id=str(pid), qr_token_seen="not-the-token", gross_mg=19950)
    assert r.status_code == 200
    assert set(r.json()["flags"]) == {"token_mismatch", "reading_differs"}
    with Session() as s:
        p = s.get(Photo, pid)
        assert p.manual_override is True and p.qr_token_seen == "not-the-token"
        assert {"token_mismatch", "reading_differs"} <= set(p.flags)

    o2 = _draft(api, shop_id, karigar_id)
    r2, _ = _issue(api, o2, qr_token_seen=None)
    assert "token_missing" in r2.json()["flags"]


def test_issue_validation(api, shop_id, karigar_id):
    o = _draft(api, shop_id, karigar_id)
    for bad in ({"gross_mg": 0}, {"purity_ppt": 1000}, {"photo_id": str(uuid.uuid4())}):
        r, _ = _issue(api, o, **bad)
        assert r.status_code == 422, bad
    assert api.post("/api/orders/Z-9999/issue", json={}).status_code in (404, 422)


def test_shop_summary_and_karigars(api, Session, shop_id, karigar_id):
    soon = (date.today() + timedelta(days=1)).isoformat()
    a = _draft(api, shop_id, karigar_id, due_date=soon)
    _draft(api, shop_id, karigar_id)
    _issue(api, a)
    with Session() as s:
        s.add(Terms(id=uuid.uuid4(), shop_id=shop_id, karigar_id=karigar_id, process="filigree",
                    wastage_allowance_ppt=40, labour_rate_paise_per_g=35000, sweepings_owner="karigar"))
        s.commit()
    r = api.get(f"/api/shops/{shop_id}/summary").json()
    assert r["gold_out_fine_mg"] == 18235
    assert r["orders_by_status"] == {"issued": 1, "draft": 1}
    assert r["due_soon"] == [a["code"]] and r["ledger_entries"] == 1
    ks = api.get(f"/api/shops/{shop_id}/karigars").json()
    assert [k["id"] for k in ks] == [str(karigar_id)] and ks[0]["name"] == "Test Karigar"
    assert any(s["id"] == str(shop_id) for s in api.get("/api/shops").json())
    assert api.get(f"/api/shops/{uuid.uuid4()}/summary").status_code == 404
