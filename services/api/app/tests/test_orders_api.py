import uuid

import pytest

from app.domain import ledger


def _order(api, shop_id, karigar_id, **kw):
    body = {"shop_id": str(shop_id), "karigar_id": str(karigar_id), "process": "casting", **kw}
    return api.post("/api/orders", json=body)


def test_create_order_defaults(api, shop_id, karigar_id):
    r = _order(api, shop_id, karigar_id, design="Jhumka pair", pieces=2,
               due_date="2026-12-20", occasion_date="2026-12-24")
    assert r.status_code == 201, r.text
    o = r.json()
    assert o["status"] == "draft" and o["pieces"] == 2 and o["synthetic"] is False
    assert o["code"].startswith("A-") and len(o["qr_token"]) >= 16


def test_auto_codes_increase_and_custom_codes_are_unique(api, shop_id, karigar_id):
    a = _order(api, shop_id, karigar_id).json()["code"]
    b = _order(api, shop_id, karigar_id).json()["code"]
    assert int(b.split("-")[1]) == int(a.split("-")[1]) + 1
    code = f"B-{uuid.uuid4().int % 900000 + 100000}"
    assert _order(api, shop_id, karigar_id, code=code).status_code == 201
    assert _order(api, shop_id, karigar_id, code=code).status_code == 409


@pytest.mark.parametrize("bad", [
    {"process": "polishing"},                                   # not a known process
    {"pieces": 0},
    {"due_date": "2026-12-25", "occasion_date": "2026-12-20"},  # due after the occasion
    {"code": "a1042"},
])
def test_create_order_validation(api, shop_id, karigar_id, bad):
    assert _order(api, shop_id, karigar_id, **bad).status_code == 422


def test_unknown_shop_or_karigar(api, shop_id, karigar_id):
    assert _order(api, uuid.uuid4(), karigar_id).status_code == 422
    assert _order(api, shop_id, uuid.uuid4()).status_code == 422


def test_list_filters(api, shop_id, karigar_id):
    code = _order(api, shop_id, karigar_id).json()["code"]
    _order(api, shop_id, karigar_id)
    rows = api.get("/api/orders", params={"shop_id": str(shop_id)}).json()
    assert len(rows) == 2
    api.post(f"/api/orders/{code}/status", json={"status": "issued"})
    rows = api.get("/api/orders", params={"shop_id": str(shop_id), "status": "issued"}).json()
    assert [r["code"] for r in rows] == [code]


def test_status_lifecycle(api, shop_id, karigar_id):
    code = _order(api, shop_id, karigar_id).json()["code"]
    for s in ("issued", "in_progress", "returned", "reconciled", "settled"):
        r = api.post(f"/api/orders/{code}/status", json={"status": s})
        assert r.status_code == 200 and r.json()["status"] == s
    r = api.post(f"/api/orders/{code}/status", json={"status": "disputed"})
    assert r.status_code == 409 and "allowed: none" in r.json()["detail"]


def test_illegal_jump_is_rejected(api, shop_id, karigar_id):
    code = _order(api, shop_id, karigar_id).json()["code"]
    r = api.post(f"/api/orders/{code}/status", json={"status": "settled"})
    assert r.status_code == 409


def test_detail_balance_and_terms(api, Session, shop_id, karigar_id):
    o = _order(api, shop_id, karigar_id).json()
    d = api.get(f"/api/orders/{o['code']}").json()
    assert d["terms"] is None and d["ledger_entry_count"] == 0 and d["balance"]["issued"] == 0

    api.put("/api/terms", json={"shop_id": str(shop_id), "karigar_id": str(karigar_id),
                                "process": "casting", "wastage_allowance_ppt": 30,
                                "labour_rate_paise_per_piece": 150000, "sweepings_owner": "jeweller"})
    with Session() as s:
        ledger.append(s, shop_id, kind="ISSUE", order_id=uuid.UUID(o["id"]), gross_mg=10000, purity_ppt=916)
        ledger.append(s, shop_id, kind="RETURN_PIECE", order_id=uuid.UUID(o["id"]), gross_mg=9700, purity_ppt=916)
        s.commit()
    d = api.get(f"/api/orders/{o['code']}").json()
    assert d["terms"]["wastage_allowance_ppt"] == 30 and d["ledger_entry_count"] == 2
    assert d["balance"] == api.get(f"/api/orders/{o['code']}/balance").json()
    assert d["balance"]["issued"] == 9160 and d["balance"]["observed_loss"] == 275
    assert d["balance"]["wastage_ppt"] == 30


def test_unknown_order_is_404(api):
    assert api.get("/api/orders/Z-999999").status_code == 404
    assert api.get("/api/orders/Z-999999/balance").status_code == 404


# ---------- terms ----------

def _terms(**kw):
    return {"process": "filigree", "wastage_allowance_ppt": 40, "labour_rate_paise_per_g": 35000,
            "sweepings_owner": "karigar", **kw}


def test_terms_upsert_replaces(api, shop_id, karigar_id):
    ids = {"shop_id": str(shop_id), "karigar_id": str(karigar_id)}
    first = api.put("/api/terms", json={**ids, **_terms()}).json()
    second = api.put("/api/terms", json={**ids, **_terms(wastage_allowance_ppt=35,
                                                         sweepings_owner="split",
                                                         sweepings_split_karigar_pct=60)}).json()
    assert first["id"] == second["id"]
    assert second["wastage_allowance_ppt"] == 35 and second["sweepings_split_karigar_pct"] == 60
    assert second["agreed_at"] is not None
    rows = api.get("/api/terms", params=ids).json()
    assert len(rows) == 1


@pytest.mark.parametrize("bad", [
    {"labour_rate_paise_per_piece": 1000},                     # both labour rates given
    {"labour_rate_paise_per_g": None},                         # no labour rate
    {"sweepings_owner": "split"},                              # split without a percentage
    {"sweepings_split_karigar_pct": 50},                       # percentage without split
    {"wastage_allowance_ppt": -1},
])
def test_terms_validation(api, shop_id, karigar_id, bad):
    body = {"shop_id": str(shop_id), "karigar_id": str(karigar_id), **_terms(**bad)}
    assert api.put("/api/terms", json=body).status_code == 422
