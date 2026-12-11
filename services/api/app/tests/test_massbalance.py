from types import SimpleNamespace as E

from app.domain.massbalance import balance


def test_hero_order_before_and_after_recovery():
    # build.md 5.3: issued 18235, loss 1185 (65 ppt), recovered 620, unexplained 565 (31 ppt)
    entries = [E(kind="ISSUE", fine_mg=18235), E(kind="RETURN_PIECE", fine_mg=16299),
               E(kind="RETURN_SCRAP", fine_mg=751)]
    b = balance(entries)
    assert (b["issued"], b["observed_loss"], b["wastage_ppt"]) == (18235, 1185, 65)
    assert (b["recovered"], b["unexplained"], b["unexplained_ppt"]) == (0, 1185, 65)

    b = balance(entries + [E(kind="RECOVERY_ALLOC", fine_mg=620)])
    assert (b["observed_loss"], b["wastage_ppt"]) == (1185, 65)
    assert (b["recovered"], b["unexplained"], b["unexplained_ppt"]) == (620, 565, 31)


def test_terms_always_add_up():
    b = balance([E(kind="ISSUE", fine_mg=10000), E(kind="ISSUE", fine_mg=5000),
                 E(kind="RETURN_PIECE", fine_mg=13900), E(kind="RETURN_SCRAP", fine_mg=600),
                 E(kind="RECOVERY_ALLOC", fine_mg=300)])
    assert b["issued"] == b["piece"] + b["scrap"] + b["recovered"] + b["unexplained"]
    assert b["issued"] == 15000 and b["unexplained"] == 200


def test_nothing_issued_yet():
    b = balance([])
    assert b == {"issued": 0, "piece": 0, "scrap": 0, "recovered": 0, "observed_loss": 0,
                 "unexplained": 0, "wastage_ppt": 0, "unexplained_ppt": 0}


def test_adjustments_do_not_count_as_returns():
    b = balance([E(kind="ISSUE", fine_mg=1000), E(kind="ADJUSTMENT", fine_mg=50),
                 E(kind="RETURN_PIECE", fine_mg=950)])
    assert b["observed_loss"] == 50
