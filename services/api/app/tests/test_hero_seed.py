"""M2 acceptance: A-1042 shows 6.5% observed loss via the API (build.md section 15)."""
from app.domain import ledger
from data.synth.hero import HERO_CODE, SHOP_ID, seed_hero


def test_hero_order_shows_6_5_percent_via_api(api, Session):
    with Session() as s:
        seed_hero(s)
    d = api.get(f"/api/orders/{HERO_CODE}").json()
    assert d["balance"] == {"issued": 18235, "piece": 16299, "scrap": 751, "recovered": 0,
                            "observed_loss": 1185, "unexplained": 1185,
                            "wastage_ppt": 65, "unexplained_ppt": 65}
    assert d["status"] == "returned" and d["synthetic"] is True
    assert d["process"] == "filigree" and d["ledger_entry_count"] == 3
    assert d["terms"]["wastage_allowance_ppt"] == 40 and d["terms"]["sweepings_owner"] == "karigar"


def test_hero_seed_is_idempotent_and_chain_is_valid(api, Session):
    with Session() as s:
        first = seed_hero(s).id
        second = seed_hero(s).id
        assert first == second
        assert ledger.verify(s, SHOP_ID) == {"ok": True, "head": ledger.entries(s, SHOP_ID)[-1].hash,
                                             "count": 3}
        assert all(e.synthetic for e in ledger.entries(s, SHOP_ID))
    rows = api.get("/api/orders", params={"shop_id": str(SHOP_ID)}).json()
    assert [r["code"] for r in rows] == [HERO_CODE]
