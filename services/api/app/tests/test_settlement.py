"""M11: settlement lines (build.md 5.8), the two-approval gate, voice approval, simulated UPI, the agent guard.

Acceptance (build.md 15): "Cannot pay without both approvals (tested)".
"""
import uuid

import pytest

from app.agents import runner, settlement_agent as sa, tools
from app.config import settings
from app.domain import settlement as st
from app.models import Terms
from app.tests.test_wastage import _issued, _return


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "LYZR_API_KEY", "")
    monkeypatch.setattr(settings, "DEMO_SAFE_MODE", "auto")
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
    runner.configure(enabled=False)


@pytest.fixture
def terms(Session, shop_id, karigar_id):
    with Session() as s:
        s.add(Terms(id=uuid.uuid4(), shop_id=shop_id, karigar_id=karigar_id, process="filigree",
                    wastage_allowance_ppt=40, labour_rate_paise_per_g=35000, sweepings_owner="karigar"))
        s.commit()


def _returned(api, shop_id, karigar_id, piece=18600, scrap=250):
    code = _issued(api, shop_id, karigar_id)                   # 20.000 g at 916 = 18.320 g fine
    assert _return(api, code, piece, scrap).status_code == 200
    return code


class _T:
    labour_rate_paise_per_g, labour_rate_paise_per_piece, wastage_allowance_ppt = 35000, None, 40


class _O:
    pieces = 1


def test_draft_lines_as_build_md_5_8():
    bal = {"issued": 18320, "piece": 17038, "unexplained": 1053}
    lines = st.draft(_O(), _T(), bal)
    assert lines == [{"code": "LABOUR", "paise": 596330}, {"code": "GST_5PCT_ON_JOBWORK", "paise": 29816},
                     {"code": "WASTAGE_WITHIN_ALLOWANCE_MG", "mg": 732},
                     {"code": "EXCESS_LOSS_FOR_DISCUSSION_MG", "mg": 321}]
    assert st.total_paise(lines) == 596330 + 29816                  # the excess loss is never deducted
    within = st.draft(_O(), _T(), {**bal, "unexplained": 500})
    assert [l["code"] for l in within][-1] == "WASTAGE_WITHIN_ALLOWANCE_MG"

    class PerPiece(_T):
        labour_rate_paise_per_g, labour_rate_paise_per_piece = None, 120000

    class Two:
        pieces = 2
    assert st.draft(Two(), PerPiece(), bal)[0] == {"code": "LABOUR", "paise": 240000}


def test_cannot_pay_without_both_approvals(api, shop_id, karigar_id, terms):
    code = _returned(api, shop_id, karigar_id)
    r = api.post(f"/api/orders/{code}/settlement")
    assert r.status_code == 201, r.text
    s = r.json()
    assert s["status"] == "pending_approval" and s["total_paise"] == 626146 and s["labour_paise"] == 596330
    assert all(l["reason_jeweller"] and l["reason_karigar"] for l in s["lines"])
    sid = s["id"]

    assert api.post(f"/api/settlements/{sid}/pay").status_code == 409            # nobody approved
    v = api.post(f"/api/settlements/{sid}/approve", json={"decision": "approve"}).json()
    assert v["status"] == "pending_approval" and v["approvals"]["karigar"] is None
    r = api.post(f"/api/settlements/{sid}/pay")
    assert r.status_code == 409 and "karigar" in r.json()["detail"]               # jeweller only

    # the karigar answers the spoken summary with a plain "হ্যাঁ"
    out = api.post(f"/api/karigar-sim/{karigar_id}/inbound", data={"text": "হ্যাঁ", "lang": "bn"}).json()
    assert out["intent"]["intent"] == "approve_settlement" and "6261.46" in out["reply"]["text"]
    v = api.get(f"/api/settlements/{sid}").json()
    assert v["status"] == "approved" and v["approvals"]["karigar"]["transcript"] == "হ্যাঁ" and v["can_pay"]

    paid = api.post(f"/api/settlements/{sid}/pay").json()
    assert paid["status"] == "paid" and paid["upi_ref"].startswith("SIMUPI-") and paid["simulated"]
    assert paid["order_status"] == "settled"
    assert api.post(f"/api/settlements/{sid}/pay").json()["upi_ref"] == paid["upi_ref"]   # paying twice: once
    kinds = [i["kind"] for i in api.get(f"/api/orders/{code}/timeline").json()["items"]]
    assert {"settlement", "approval_approve", "settlement_paid"} <= set(kinds)


def test_karigar_only_cannot_pay_and_a_no_rejects(api, shop_id, karigar_id, terms):
    code = _returned(api, shop_id, karigar_id)
    sid = api.post(f"/api/orders/{code}/settlement").json()["id"]
    api.post(f"/api/karigar-sim/{karigar_id}/inbound", data={"text": "হ্যাঁ", "lang": "bn"})
    assert api.get(f"/api/settlements/{sid}").json()["approvals"]["karigar"]["decision"] == "approve"
    assert api.post(f"/api/settlements/{sid}/pay").status_code == 409             # karigar only
    v = api.post(f"/api/settlements/{sid}/approve", json={"decision": "reject"}).json()
    assert v["status"] == "rejected"
    assert api.post(f"/api/settlements/{sid}/pay").status_code == 409
    assert api.post(f"/api/settlements/{sid}/approve", json={"decision": "approve"}).status_code == 409
    again = api.post(f"/api/orders/{code}/settlement")                           # a new draft after a no
    assert again.status_code == 201 and again.json()["id"] != sid


def test_karigar_no_rejects_by_voice(api, shop_id, karigar_id, terms):
    code = _returned(api, shop_id, karigar_id)
    sid = api.post(f"/api/orders/{code}/settlement").json()["id"]
    out = api.post(f"/api/karigar-sim/{karigar_id}/inbound", data={"text": "না", "lang": "bn"}).json()
    assert out["intent"]["intent"] == "reject_settlement"
    assert api.get(f"/api/settlements/{sid}").json()["status"] == "rejected"


def test_draft_needs_the_piece_back_and_terms(api, shop_id, karigar_id, terms, session):
    code = _issued(api, shop_id, karigar_id)
    assert api.post(f"/api/orders/{code}/settlement").status_code == 409
    other = _issued(api, shop_id, karigar_id, process="casting")                 # no casting terms
    _return(api, other, 18000, 300)
    r = api.post(f"/api/orders/{other}/settlement")
    assert r.status_code == 409 and "labour rate" in r.json()["detail"]


def test_agents_can_propose_but_never_approve_or_pay(api, shop_id, karigar_id, terms, session):
    assert not any(("approve" in n or "pay" in n) for n in tools.TOOLS)
    code = _returned(api, shop_id, karigar_id)
    lines = tools.TOOLS["compute_settlement"].fn(session, None, {"order_code": code})
    assert lines["total_paise"] == 626146
    p = tools.TOOLS["propose_settlement"].fn(session, None, {"order_code": code})
    assert p["status"] == "pending_approval"
    assert tools.TOOLS["propose_settlement"].fn(session, None, {"order_code": code})["settlement_id"] == p["settlement_id"]


def test_guard_rejects_changed_amounts_and_accepts_the_order_code():
    c = {"lines": [{"code": "LABOUR", "paise": 596330}, {"code": "GST_5PCT_ON_JOBWORK", "paise": 29816},
                   {"code": "WASTAGE_WITHIN_ALLOWANCE_MG", "mg": 732}], "total_paise": 626146,
         "balance": {"piece": 17038}, "terms": {"labour_rate_paise_per_g": 35000, "labour_rate_paise_per_piece": None,
                                                "wastage_allowance_ppt": 40}}

    class O:
        code, process, pieces = "A-1145", "filigree", 1
    f = sa.facts(O(), c, "hi")
    good = sa.fallback(f)
    assert sa.check(good, f) == [] and "A-1145" in good["summary_karigar_voice"]
    bad = {**good, "summary_karigar_voice": "A-1145: कुल ₹6300.00"}
    assert any("6300.00" in p for p in sa.check(bad, f))
    english = {**good, "reasons": [{**r, "karigar": "Labour paid"} for r in good["reasons"]]}
    assert "karigar text not in the karigar's script" in sa.check(english, f)


def test_real_upi_link_and_utr_still_need_both_approvals(api, shop_id, karigar_id, terms):
    code = _returned(api, shop_id, karigar_id)
    sid = api.post(f"/api/orders/{code}/settlement").json()["id"]
    assert api.get(f"/api/settlements/{sid}").json()["pay_to"] is None                  # no UPI id saved yet
    assert api.put(f"/api/karigars/{karigar_id}/upi", json={"upi_id": "not a vpa"}).status_code == 422
    assert api.put(f"/api/karigars/{karigar_id}/upi", json={"upi_id": "test.karigar@okbank"}).status_code == 200
    link = api.get(f"/api/settlements/{sid}").json()["pay_to"]["link"]
    assert link.startswith("upi://pay?pa=test.karigar%40okbank&pn=") and "&am=6261.46&cu=INR" in link
    utr = "412345678901"
    assert api.post(f"/api/settlements/{sid}/pay", json={"utr": utr}).status_code == 409   # no approvals: a UTR cannot skip them
    api.post(f"/api/settlements/{sid}/approve", json={"decision": "approve"})
    assert api.post(f"/api/settlements/{sid}/pay", json={"utr": utr}).status_code == 409   # karigar has not said yes
    api.post(f"/api/karigar-sim/{karigar_id}/inbound", data={"text": "হ্যাঁ", "lang": "bn"})
    assert api.post(f"/api/settlements/{sid}/pay", json={"utr": "12"}).status_code == 409   # not a UTR
    paid = api.post(f"/api/settlements/{sid}/pay", json={"utr": utr}).json()
    assert paid["status"] == "paid" and paid["upi_ref"] == utr and paid["simulated"] is False
    assert paid["order_status"] == "settled"
