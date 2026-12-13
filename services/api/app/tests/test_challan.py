"""M5 acceptance (build.md section 15): "PDF has all Rule 55 fields; CSV headers match the GSTN template".

Rule 55(1) fields checked in the PDF text: date and number; name, address and GSTIN of the
consigner; name, address and GSTIN (or 'Unregistered') of the consignee; HSN and description;
quantity with unit; taxable value; tax rate and amount; place of supply when inter-state;
signature. Rule 55(2): original, duplicate and triplicate copies.
"""
import csv
import io
import uuid
import zipfile
from datetime import date, datetime, timedelta, timezone

import pytest
from pypdf import PdfReader

from app import gst
from app.domain import challan as ch
from app.domain import itc04, ledger
from app.models import Challan, Karigar, Order, Shop, User

IST = timezone(timedelta(hours=5, minutes=30))


def demo_gstin(state: str, pan: str) -> str:
    first14 = f"{state}{pan}1Z"
    return first14 + gst.gstin_check_digit(first14)


SHOP_GSTIN = demo_gstin("29", "AAPFT1234K")


@pytest.fixture
def world(Session):
    """A registered jeweller and an unregistered karigar working in Karnataka."""
    with Session() as s:
        shop = Shop(id=uuid.uuid4(), name="Kanaka Jewellers", gstin=SHOP_GSTIN, state_code="29",
                    address="12 Avenue Road, Bengaluru")
        u = User(id=uuid.uuid4(), role="karigar", name="Biswajit Karmakar", language="bn")
        s.add_all([shop, u])
        s.flush()
        k = Karigar(id=uuid.uuid4(), user_id=u.id, workshop_address="4th Cross, Nagarthpet, Bengaluru", state_code="29")
        s.add(k)
        s.commit()
        return {"shop": shop.id, "karigar": k.id}


def _order(s, w, code=None, process="filigree", design="Jhumka pair"):
    o = Order(id=uuid.uuid4(), code=code or f"T-{uuid.uuid4().hex[:6]}", shop_id=w["shop"], karigar_id=w["karigar"],
              process=process, design=design, pieces=1, status="draft", qr_token=uuid.uuid4().hex[:16])
    s.add(o)
    s.flush()
    return o


def _issue(s, w, o, gross=19907, when=datetime(2026, 11, 20, 10, 30, tzinfo=IST)):
    e = ledger.append(s, w["shop"], kind="ISSUE", order_id=o.id, gross_mg=gross, purity_ppt=916, client_created_at=when)
    c = ch.create_for_entry(s, e)
    s.commit()
    return e, c


# --- small pure helpers ------------------------------------------------------------------------
@pytest.mark.parametrize("d,fy", [(date(2026, 12, 12), "26-27"), (date(2027, 3, 31), "26-27"),
                                  (date(2027, 4, 1), "27-28"), (date(2026, 4, 1), "26-27"), (date(2026, 3, 31), "25-26")])
def test_financial_year(d, fy):
    assert ch.financial_year(d) == fy


def test_rupees_use_indian_grouping():
    assert ch.rupees(23705500) == "2,37,055.00"
    assert ch.rupees(12345678901) == "12,34,56,789.01"
    assert ch.rupees(99) == "0.99"


def test_value_is_fine_gold_times_rate_half_even():
    assert ch.value_paise(18235) == 18235 * gst.DEMO_GOLD_RATE_PAISE_PER_G_FINE // 1000
    assert ch.value_paise(1, rate_paise_per_g=500) == 0      # 0.5 paise rounds to even (0)
    assert ch.value_paise(3, rate_paise_per_g=500) == 2      # 1.5 paise rounds to even (2)


def test_gstin_check_digit():
    g = demo_gstin("29", "AAPFS4210K")
    assert gst.check_gstin(g).ok
    bad = g[:-1] + ("A" if g[-1] != "A" else "B")
    assert gst.check_gstin(bad).reason == "check digit does not match"
    assert gst.check_gstin("29ABC").reason == "must be 15 letters and digits"
    assert gst.check_gstin(None).reason == "missing"
    assert gst.state_of(g) == "29"


# --- numbering ---------------------------------------------------------------------------------
def test_numbers_are_sequential_per_shop_and_restart_each_financial_year(Session, world):
    with Session() as s:
        numbers = []
        for when in (datetime(2026, 11, 20, tzinfo=IST), datetime(2026, 12, 1, tzinfo=IST),
                     datetime(2027, 3, 31, 18, tzinfo=IST), datetime(2027, 4, 1, 9, tzinfo=IST)):
            _, c = _issue(s, world, _order(s, world), when=when)
            numbers.append(c.number)
    assert numbers == ["DC/26-27/00001", "DC/26-27/00002", "DC/26-27/00003", "DC/27-28/00001"]
    assert all(len(n) <= gst.CHALLAN_NUMBER_MAX and set(n) <= set("DC/0123456789-") for n in numbers)


def test_two_shops_have_independent_series(Session, world):
    with Session() as s:
        other = Shop(id=uuid.uuid4(), name="Other", gstin=demo_gstin("29", "AAPFO9999Q"), state_code="29", address="x")
        s.add(other)
        s.flush()
        w2 = {"shop": other.id, "karigar": world["karigar"]}
        _, a = _issue(s, world, _order(s, world))
        _, b = _issue(s, w2, _order(s, w2))
    assert a.number == b.number == "DC/26-27/00001"


def test_one_challan_per_entry(Session, world):
    with Session() as s:
        e, c = _issue(s, world, _order(s, world))
        again = ch.create_for_entry(s, e)
        assert again.id == c.id
        assert s.query(Challan).filter(Challan.ledger_entry_id == e.id).count() == 1


# --- content -----------------------------------------------------------------------------------
def test_out_challan_payload(Session, world):
    with Session() as s:
        o = _order(s, world, design="Bridal filigree necklace")
        e, c = _issue(s, world, o)
        p = c.payload
    assert c.direction == "out" and c.hsn == gst.HSN_GOLD and float(c.qty_g) == 19.907
    assert p["consigner"]["name"] == "Kanaka Jewellers" and p["consigner"]["gstin"] == SHOP_GSTIN
    assert p["consignee"]["name"] == "Biswajit Karmakar" and p["consignee"]["registered"] is False
    assert p["lines"][0]["fine_mg"] == 18235 and p["lines"][0]["uqc"] == "GMS"
    assert p["total_value_paise"] == ch.value_paise(18235)
    assert p["inter_state"] is False and p["place_of_supply"] is None
    assert p["ledger"]["hash"] == e.hash and p["ledger"]["seq"] == e.seq
    assert p["missing"] == []


def test_return_challan_carries_piece_and_scrap_against_original(Session, world):
    with Session() as s:
        o = _order(s, world)
        _, out = _issue(s, world, o)
        ledger.append(s, world["shop"], kind="RETURN_SCRAP", order_id=o.id, gross_mg=820, purity_ppt=916)
        piece = ledger.append(s, world["shop"], kind="RETURN_PIECE", order_id=o.id, gross_mg=17794, purity_ppt=916,
                              client_created_at=datetime(2026, 12, 3, 17, 45, tzinfo=IST))
        back = ch.create_for_entry(s, piece)
        s.commit()
        p = back.payload
    assert back.direction == "back" and back.number == "DC/26-27/00002"
    assert [ln["hsn"] for ln in p["lines"]] == [gst.HSN_ARTICLE, gst.HSN_SCRAP]
    assert p["consigner"]["name"] == "Biswajit Karmakar" and p["consignee"]["name"] == "Kanaka Jewellers"
    assert p["original_challan"] == {"number": out.number, "date": "2026-11-20"}
    assert p["total_gross_mg"] == 17794 + 820
    assert ch.missing_fields(p) == []          # an unregistered job worker is not a missing field


def test_inter_state_job_worker_gets_place_of_supply(Session, world):
    with Session() as s:
        k = s.get(Karigar, world["karigar"])
        k.gstin = demo_gstin("19", "AAAPK1111M")          # registered in West Bengal
        s.flush()
        _, c = _issue(s, world, _order(s, world))
    assert c.payload["inter_state"] is True
    assert c.payload["place_of_supply"] == "19-West Bengal"


def test_missing_fields_are_reported_not_blocking(Session, world):
    with Session() as s:
        shop = s.get(Shop, world["shop"])
        shop.gstin, shop.address = None, None
        s.flush()
        _, c = _issue(s, world, _order(s, world))
    assert c is not None
    assert "principal GSTIN (missing)" in c.payload["missing"] and "principal address" in c.payload["missing"]


def test_pdf_has_every_rule_55_field(Session, world):
    with Session() as s:
        o = _order(s, world, design="Bridal filigree necklace")
        e, c = _issue(s, world, o)
        data = ch.pdf_bytes(s, c)
    reader = PdfReader(io.BytesIO(data))
    assert len(reader.pages) == 3                                             # Rule 55(2): three copies
    first = " ".join(reader.pages[0].extract_text().split())
    alltext = " ".join(p.extract_text() for p in reader.pages)
    for needle in [
        "DC/26-27/00001", "20-11-2026",                                       # number and date
        "Kanaka Jewellers", "12 Avenue Road, Bengaluru", SHOP_GSTIN,         # consigner
        "Biswajit Karmakar", "Nagarthpet", "Unregistered",                   # consignee
        "7108", "Bridal filigree necklace",                                   # HSN and description
        "19.907", "GMS",                                                      # quantity and unit
        ch.rupees(ch.value_paise(18235)),                                     # value
        "3.0%", "Tax amount",                                                 # tax rate and amount
        "Signature",                                                          # signature
        e.hash[:32],                                                          # ledger link
    ]:
        assert needle in first, needle
    for label in gst.COPIES:
        assert label.upper() in alltext.upper().replace(" ", " "), label


def test_pdf_shows_place_of_supply_when_inter_state(Session, world):
    with Session() as s:
        k = s.get(Karigar, world["karigar"])
        k.gstin = demo_gstin("19", "AAAPK1111M")
        s.flush()
        _, c = _issue(s, world, _order(s, world))
        text = PdfReader(io.BytesIO(ch.pdf_bytes(s, c))).pages[0].extract_text()
    assert "Place of supply" in text.replace("PLACE OF SUPPLY", "Place of supply") and "West Bengal" in text
    assert "IGST" in text


# --- ITC-04 ------------------------------------------------------------------------------------
def test_itc04_headers_match_the_gstn_offline_tool():
    # copied from the GSTN ITC-04 offline tool v2.11 screenshots in the official user manual
    assert itc04.TABLE_4[:10] == [
        "GSTIN of Job Worker (JW)", "State (in case of unregistered JW)", "Job Worker's Type", "Challan Number",
        "Challan Date (dd-mm-yyyy)", "Types of Goods", "Description of Goods", "Unique Quantity Code (UQC)",
        "Quantity", "Taxable Value (in Rupees)"]
    assert itc04.TABLE_5A == [
        "GSTIN of Job Worker(JW)", "State (in case of unregistered JW)", "Original Challan Number issued by Principal",
        "Original Challan Date issued by Principal (dd-mm-yyyy)", "Challan Number issued by Job worker",
        "Challan Date issued by worker (dd-mm-yyyy)", "Nature of Job Work done", "Description of Goods",
        "Unique Quantity Code (UQC)", "Quantity", "Unique Quantity Code (UQC)", "Quantity", "Action"]


@pytest.mark.parametrize("code,start,end,due", [
    ("H1", date(2026, 4, 1), date(2026, 9, 30), date(2026, 10, 25)),
    ("H2", date(2026, 10, 1), date(2027, 3, 31), date(2027, 4, 25)),
    ("FY", date(2026, 4, 1), date(2027, 3, 31), date(2027, 4, 25)),
])
def test_itc04_periods(code, start, end, due):
    p = itc04.period("26-27", code)
    assert (p.start, p.end, p.due) == (start, end, due)


def test_itc04_rows_for_issue_and_return(Session, world):
    with Session() as s:
        o = _order(s, world, design="Bridal filigree necklace with a very long design name that will not fit")
        _issue(s, world, o)
        ledger.append(s, world["shop"], kind="RETURN_SCRAP", order_id=o.id, gross_mg=820, purity_ppt=916)
        piece = ledger.append(s, world["shop"], kind="RETURN_PIECE", order_id=o.id, gross_mg=17794, purity_ppt=916,
                              client_created_at=datetime(2026, 12, 3, 17, 45, tzinfo=IST))
        ch.create_for_entry(s, piece)
        s.commit()
        data = itc04.build(s, world["shop"], itc04.period("26-27", "H2"))
    t4, t5 = data["table4"]["rows"], data["table5a"]["rows"]
    assert len(t4) == 1 and len(t5) == 2
    r = dict(zip(itc04.TABLE_4, t4[0]))
    assert r["GSTIN of Job Worker (JW)"] == "" and r["State (in case of unregistered JW)"] == "29-Karnataka"
    assert r["Challan Number"] == "DC/26-27/00001" and r["Challan Date (dd-mm-yyyy)"] == "20-11-2026"
    assert r["Quantity"] == "19.91" and r["Types of Goods"] == "Inputs"
    assert len(r["Description of Goods"]) <= gst.ITC04_DESC_MAX_TABLE4
    assert not r["Description of Goods"].endswith(("wit", "witho"))            # cut at a word boundary
    piece_row, scrap_row = t5
    assert piece_row[2:4] == ["DC/26-27/00001", "20-11-2026"]
    assert piece_row[9] == "17.79" and piece_row[11] == "1.29"                 # 19.907 - 17.794 - 0.820 = 1.293 g lost
    assert scrap_row[9] == "0.82" and scrap_row[11] == ""
    assert data["totals"]["losses_gross_mg"] == 1290


def test_itc04_csv_and_zip(Session, world):
    with Session() as s:
        _issue(s, world, _order(s, world))
        data = itc04.build(s, world["shop"], itc04.period("26-27", "H2"))
    raw = itc04.to_csv(data["table4"]["headers"], data["table4"]["rows"])
    assert raw.startswith("﻿".encode()) and b"\r\n" in raw
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    assert rows[0] == itc04.TABLE_4 and len(rows) == 2
    z = zipfile.ZipFile(io.BytesIO(itc04.to_zip(data, "Kanaka Jewellers")))
    assert sorted(z.namelist()) == ["ITC-04_H2_26-27_table4.csv", "ITC-04_H2_26-27_table5a.csv", "README.txt"]


# --- API ---------------------------------------------------------------------------------------
def test_issue_api_creates_challan_once(api, Session, world):
    r = api.post("/api/orders", json={"shop_id": str(world["shop"]), "karigar_id": str(world["karigar"]), "process": "filigree"})
    o = r.json()
    body = {"client_uuid": str(uuid.uuid4()), "client_created_at": "2026-12-12T10:30:00+05:30",
            "gross_mg": 10000, "purity_ppt": 916}
    first = api.post(f"/api/orders/{o['code']}/issue", json=body).json()
    again = api.post(f"/api/orders/{o['code']}/issue", json=body).json()
    assert first["challan"]["number"] == "DC/26-27/00001" and first["challan"]["direction"] == "out"
    assert again["duplicate"] is True and again["challan"]["id"] == first["challan"]["id"]
    listed = api.get(f"/api/challans?shop_id={world['shop']}").json()
    assert [c["number"] for c in listed] == ["DC/26-27/00001"]
    assert listed[0]["order_code"] == o["code"] and listed[0]["missing"] == []
    pdf = api.get(listed[0]["pdf_url"])
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf" and pdf.content[:5] == b"%PDF-"
    assert api.get(f"/api/challans/{listed[0]['id']}").json()["payload"]["number"] == "DC/26-27/00001"


def test_itc04_api(api, Session, world):
    with Session() as s:
        _issue(s, world, _order(s, world))
    r = api.get(f"/api/itc04?shop_id={world['shop']}&fy=26-27&period=H2")
    assert r.status_code == 200 and r.json()["totals"]["challans_out"] == 1
    z = api.get(f"/api/itc04/export?shop_id={world['shop']}&fy=26-27&period=H2")
    assert z.headers["content-type"] == "application/zip"
    csv4 = api.get(f"/api/itc04/export?shop_id={world['shop']}&fy=26-27&period=H2&table=4")
    assert csv4.text.lstrip("﻿").splitlines()[0].startswith("GSTIN of Job Worker (JW)")
    assert api.get(f"/api/itc04?shop_id={world['shop']}&fy=26-27&period=Q3").status_code == 422
    assert api.get(f"/api/itc04?shop_id={world['shop']}&fy=2026&period=H1").status_code == 422


def test_entry_proof_endpoint(api, Session, world):
    with Session() as s:
        e, _ = _issue(s, world, _order(s, world))
    ok = api.get(f"/api/ledger/{world['shop']}/entries/{e.seq}?hash={e.hash}").json()
    assert ok["hash_matches"] is True and ok["chain"]["ok"] is True
    assert api.get(f"/api/ledger/{world['shop']}/entries/{e.seq}?hash=deadbeef").json()["hash_matches"] is False
    assert api.get(f"/api/ledger/{world['shop']}/entries/99").status_code == 404
