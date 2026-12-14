"""M10 acceptance (build.md 15): "A-1042 drops to 3.1%; unattributed shown; sums exact". Also the slip checks
(build.md 6.3), the Slip Reader's rule reader and guard, and a lot that spans two jewellers."""
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.agents import runner, slip_reader
from app.config import settings
from app.domain import ledger
from app.models import Allocation, LedgerEntry, Order, Shop, Terms
from data.synth import hero, hero_lot

IST = timezone(timedelta(hours=5, minutes=30))


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "LYZR_API_KEY", "")
    monkeypatch.setattr(settings, "DEMO_SAFE_MODE", "auto")
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
    runner.configure(enabled=False)


def _returned(s, shop_id, karigar_id, process, issued_g, piece_g, scrap_g, back: datetime, code=None) -> Order:
    o = Order(id=uuid.uuid4(), code=code or f"T-{uuid.uuid4().hex[:6]}", shop_id=shop_id, karigar_id=karigar_id,
              process=process, status="returned", qr_token=uuid.uuid4().hex[:16])
    s.add(o)
    s.flush()
    for kind, g, at in (("ISSUE", issued_g, back - timedelta(days=9)), ("RETURN_SCRAP", scrap_g, back),
                        ("RETURN_PIECE", piece_g, back + timedelta(minutes=2))):
        ledger.append(s, shop_id, kind=kind, order_id=o.id, gross_mg=g, purity_ppt=1000, client_created_at=at)
    s.commit()
    return o


def _fields(fine_mg: int, fineness=612, lot_no=None, slip_date="2026-12-04", refiner="Sri Lakshmi Refinery"):
    gross = round(fine_mg * 1000 / fineness)
    return {"refiner_name": refiner, "lot_no": lot_no or f"LOT/2612/{uuid.uuid4().int % 10000:04d}",
            "date": slip_date, "customer_name": "Subrata Das", "gross_weight_g": gross / 1000,
            "fineness_ppt": fineness, "fine_weight_g": round(gross * fineness / 1000) / 1000,
            "period_start": "2026-11-01", "period_end": "2026-12-04"}


@pytest.fixture(scope="module")
def hero_db():
    """A database of its own: the ledger is append-only, so A-1042's recovery could not be undone for the M2 test."""
    import os

    from alembic import command
    from alembic.config import Config
    from app.tests.conftest import API_DIR, TEST_URL
    url = make_url(TEST_URL).set(database="sonasetu_test_m10")
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
        c.execute(text(f'CREATE DATABASE "{url.database}"'))
    cfg = Config(os.path.join(API_DIR, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(API_DIR, "alembic"))
    cfg.attributes["url"] = url.render_as_string(hide_password=False)
    command.upgrade(cfg, "head")
    eng = create_engine(url)
    yield sessionmaker(bind=eng, expire_on_commit=False)
    eng.dispose()
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{url.database}" WITH (FORCE)'))
    admin.dispose()


@pytest.fixture
def hero_api(hero_db):
    from fastapi.testclient import TestClient

    from app.db import get_session
    from app.main import app

    def override():
        with hero_db() as s:
            yield s
    app.dependency_overrides[get_session] = override
    yield TestClient(app)
    app.dependency_overrides.clear()


# ---------------------------------------------------------------- acceptance
def test_hero_lot_drops_a1042_to_3_1_percent_with_unattributed_and_exact_sums(hero_api, hero_db):
    api, Session = hero_api, hero_db
    with Session() as s:
        seed = hero.seed_hero(s)
        # the same karigar's casting order at a second jeweller, back on 10 Nov: the lot spans two shops
        other = Shop(id=uuid.uuid4(), name="Kanaka (test)", state_code="29")
        s.add(other)
        s.commit()
        _returned(s, other.id, hero.KARIGAR_ID, "casting", 15452, 14800, 332, datetime(2026, 11, 10, 13, 0, tzinfo=IST))
        r = hero_lot.solve(s)
    f = _fields(r, lot_no=hero_lot.LOT_NO)
    assert round(f["fine_weight_g"] * 1000) == r
    plan = api.post("/api/refiner/plan", json={"karigar_id": str(hero.KARIGAR_ID), "period_start": "2026-11-01",
                                                "period_end": "2026-12-04", "fields": f,
                                                "declared_off_platform_mg": hero_lot.OFF_PLATFORM_MG}).json()
    assert plan["problems"] == [] and plan["sums_exact"]
    out = api.post("/api/refiner/lots", json={"karigar_id": str(hero.KARIGAR_ID), "period_start": "2026-11-01",
                                               "period_end": "2026-12-04", "fields": f,
                                               "declared_off_platform_mg": hero_lot.OFF_PLATFORM_MG,
                                               "client_uuid": str(uuid.uuid4())})
    assert out.status_code == 201, out.text
    lot = out.json()
    a1042 = next(o for o in lot["orders"] if o["code"] == hero.HERO_CODE)
    assert a1042["share_mg"] == 620                                            # build.md 5.4 test (4)
    assert (a1042["unexplained_before_ppt"], a1042["unexplained_after_ppt"]) == (65, 31)
    assert lot["unattributed_mg"] > 0                                         # declared outside work takes a share
    assert lot["allocated_mg"] + lot["unattributed_mg"] == r and lot["sums_exact"]
    assert len(lot["shops"]) == 2

    d = api.get(f"/api/orders/{hero.HERO_CODE}").json()
    assert d["balance"]["recovered"] == 620 and d["balance"]["unexplained"] == 565
    assert d["balance"]["unexplained_ppt"] == 31                              # 6.5% -> 3.1%
    with Session() as s:
        for shop in {seed.shop_id, other.id}:
            assert ledger.verify(s, shop)["ok"]
        allocs = list(s.scalars(select(Allocation).where(Allocation.lot_id == uuid.UUID(lot["id"]))))
        assert sum(a.fine_mg for a in allocs) == r
        assert sum(a.unattributed for a in allocs) == 1
        for a in allocs:
            if a.unattributed:
                assert a.order_id is None
                continue
            e = s.get(LedgerEntry, a.ledger_entry_id)
            assert (e.kind, e.purity_ppt, e.fine_mg, e.ref_id, e.order_id) == ("RECOVERY_ALLOC", 1000, a.fine_mg,
                                                                                a.id, a.order_id)


def test_lot_numbers_are_unique_and_a_retry_confirms_once(api, Session, shop_id, karigar_id):
    with Session() as s:
        _returned(s, shop_id, karigar_id, "filigree", 20000, 18900, 400, datetime(2026, 11, 20, 12, tzinfo=IST))
    f = _fields(300, refiner="Kaveri Gold Refiners")
    body = {"karigar_id": str(karigar_id), "period_start": "2026-11-01", "period_end": "2026-12-04", "fields": f,
            "client_uuid": str(uuid.uuid4())}
    first = api.post("/api/refiner/lots", json=body)
    again = api.post("/api/refiner/lots", json=body)                           # same tap, retried
    assert first.status_code == 201 and again.status_code == 201 and first.json()["id"] == again.json()["id"]
    other = api.post("/api/refiner/lots", json={**body, "client_uuid": str(uuid.uuid4()),
                                                 "fields": {**f, "lot_no": f["lot_no"].lower()}})
    assert other.status_code == 409 and "already recorded" in other.json()["detail"]
    with Session() as s:
        n = s.query(LedgerEntry).filter(LedgerEntry.shop_id == shop_id, LedgerEntry.kind == "RECOVERY_ALLOC").count()
        assert n == 1


def test_caps_hold_and_the_excess_is_unattributed(api, Session, shop_id, karigar_id):
    with Session() as s:
        _returned(s, shop_id, karigar_id, "filigree", 10000, 9700, 100, datetime(2026, 11, 20, 12, tzinfo=IST))
    lot = api.post("/api/refiner/lots", json={"karigar_id": str(karigar_id), "period_start": "2026-11-01",
                                               "period_end": "2026-12-04", "fields": _fields(1000)}).json()
    assert [o["share_mg"] for o in lot["orders"]] == [200]                    # its whole loss, no more
    assert lot["orders"][0]["unexplained_after_ppt"] == 0
    assert lot["unattributed_mg"] == lot["recovered_mg"] - 200 and lot["sums_exact"]


# ---------------------------------------------------------------- slip checks (build.md 6.3)
def test_slip_problems_are_named_by_field(api, Session, karigar_id):
    f = _fields(902)
    bad = {**f, "fine_weight_g": f["fine_weight_g"] + 0.41}
    p = api.post("/api/refiner/plan", json={"karigar_id": str(karigar_id), "period_start": "2026-11-01",
                                             "period_end": "2026-12-04", "fields": bad}).json()
    assert [x["field"] for x in p["problems"]] == ["fine_weight_g"]
    late = {**f, "date": "2026-12-20"}
    p = api.post("/api/refiner/plan", json={"karigar_id": str(karigar_id), "period_start": "2026-11-01",
                                             "period_end": "2026-12-04", "fields": late}).json()
    assert [x["field"] for x in p["problems"]] == ["date"]
    r = api.post("/api/refiner/lots", json={"karigar_id": str(karigar_id), "period_start": "2026-11-01",
                                             "period_end": "2026-12-04", "fields": bad})
    assert r.status_code == 422 and "0.5%" in r.json()["detail"]


def _lines(rows: list[list[tuple[str, float]]]) -> list[dict]:
    out = []
    for i, row in enumerate(rows):
        for text, x in row:
            out.append({"text": text, "row": i, "box": [x, 0.05 + i * 0.05, 0.2, 0.025]})
    return out


def test_rule_reader_takes_values_beside_or_under_their_labels():
    lines = _lines([[("SRI LAKSHMI REFINERY", 0.2)], [("Lot No.", 0.1), (": LOT/2612/0457", 0.35)],
                    [("Date", 0.1), (": 04-12-2026", 0.35)], [("Customer", 0.1), (":Subrata Das", 0.35)],
                    [("Period", 0.1), (": 01-11-2026to04-12-2026", 0.35)],
                    [("Weight (g)", 0.45), ("Fineness", 0.7)], [("1.474", 0.45), ("612", 0.7)],
                    [("Gross (melted)", 0.1)], [("0.902", 0.45), ("999.9", 0.7)], [("Fine gold", 0.1)]])
    f = slip_reader.parse(lines)
    assert f == {"refiner_name": "SRI LAKSHMI REFINERY", "lot_no": "LOT/2612/0457", "date": "2026-12-04",
                 "customer_name": "Subrata Das", "gross_weight_g": 1.474, "fineness_ppt": 612.0,
                 "fine_weight_g": 0.902, "period_start": "2026-11-01", "period_end": "2026-12-04"}


def test_guard_keeps_only_values_printed_on_the_slip():
    text = "LOT/2612/0457\n04-12-2026\nGross 1.474 | 612\nFine gold 0.902\nSubrata Das"
    rules = {"lot_no": "LOT/2612/0457", "fine_weight_g": 0.902, "gross_weight_g": 1.474, "fineness_ppt": 612}
    answer = {**rules, "fine_weight_g": 0.903, "customer_name": "Subrata Das", "date": "2026-12-04",
              "refiner_name": "Kaveri Refiners"}
    out, source, notes = slip_reader.guard(answer, rules, text)
    assert out["fine_weight_g"] == 0.902 and source["fine_weight_g"] == "rules"          # computed, not printed
    assert out["refiner_name"] is None and source["customer_name"] == "agent"
    assert len(notes) == 2


def test_guard_unswaps_weights_when_only_the_rule_reader_adds_up():
    """Held-out miss: the agent put the fine weight in gross and the gross in fine; both are printed, so only the
    arithmetic shows it. A slip whose own arithmetic is wrong (the misprint sample) must stay as printed."""
    text = "Gross (melted) 30.002 656\nFine gold 19.681 999.9"
    rules = {"gross_weight_g": 30.002, "fineness_ppt": 656, "fine_weight_g": 19.681}
    swapped = {"gross_weight_g": 19.681, "fineness_ppt": 656, "fine_weight_g": 30.002}
    out, source, notes = slip_reader.guard(swapped, rules, text)
    assert (out["gross_weight_g"], out["fine_weight_g"]) == (30.002, 19.681)
    assert source["fine_weight_g"] == "rules" and len(notes) == 2

    misprint = "Gross weight 1.474 g\nFineness 612 / 1000\nFine gold recovered 1.312 g"
    as_printed = {"gross_weight_g": 1.474, "fineness_ppt": 612, "fine_weight_g": 1.312}
    out, source, notes = slip_reader.guard(as_printed, as_printed, misprint)
    assert out["fine_weight_g"] == 1.312 and source["fine_weight_g"] == "agent" and notes == []
