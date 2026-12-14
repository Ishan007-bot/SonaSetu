"""M9: return API, wastage model and ranges, flags, Wastage Explainer guard, order timeline (build.md 5.3, 5.5, 15)."""
import uuid
from datetime import date, timedelta

import numpy as np
import pytest
from sqlalchemy import select

from app.agents import runner, wastage_explainer as wx
from app.config import settings
from app.domain import wastage
from app.ml import wastage_model as wm
from app.models import AgentRun, Challan, LedgerEntry, Terms


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "LYZR_API_KEY", "")
    monkeypatch.setattr(settings, "DEMO_SAFE_MODE", "auto")
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
    runner.configure(enabled=False)


def _issued(api, shop_id, karigar_id, mg=20000, process="filigree"):
    due = (date.today() + timedelta(days=6)).isoformat()
    o = api.post("/api/orders", json={"shop_id": str(shop_id), "karigar_id": str(karigar_id), "process": process,
                                      "due_date": due, "occasion_date": due}).json()
    r = api.post(f"/api/orders/{o['code']}/issue", json={
        "client_uuid": str(uuid.uuid4()), "client_created_at": "2026-12-13T10:00:00+05:30",
        "gross_mg": mg, "purity_ppt": 916})
    assert r.status_code == 200, r.text
    return o["code"]


def _return(api, code, piece, scrap=None, cid=None):
    body = {"client_uuid": cid or str(uuid.uuid4()), "client_created_at": "2026-12-14T17:00:00+05:30",
            "piece": {"gross_mg": piece, "purity_ppt": 916}}
    if scrap:
        body["scrap"] = {"gross_mg": scrap, "purity_ppt": 916}
    return api.post(f"/api/orders/{code}/return", json=body)


# ---------------------------------------------------------------- model
def test_sampler_recovers_a_known_process_rate():
    rng = np.random.default_rng(3)
    true_mu = [wm.logit(0.02), wm.logit(0.05)]
    kp_proc = np.array([0] * 8 + [1] * 8)
    theta = np.array([true_mu[p] + rng.normal(0, 0.3) for p in kp_proc])
    obs_kp = np.repeat(np.arange(16), 12)
    y = theta[obs_kp] + rng.normal(0, 0.15, len(obs_kp))
    d = wm.Data(y=y, obs_kp=obs_kp, kp_proc=kp_proc, n_proc=2)
    post = wm.gibbs(d, chains=2, tune=300, draws=300, seed=1)
    mu = post["mu"].reshape(-1, 2).mean(axis=0)
    assert abs(mu[0] - true_mu[0]) < 0.3 and abs(mu[1] - true_mu[1]) < 0.3
    assert abs(post["sigma"].mean() - 0.15) < 0.05
    assert max(wm.rhat(post["mu"][:, :, p]) for p in range(2)) < 1.1


def test_range_before_any_fit_uses_published_defaults(session, karigar_id):
    r = wastage.range_for(session, karigar_id, "filigree")
    assert r["basis"] == "default" and r["low_ppt"] < 50 < r["high_ppt"] and r["percentile"] == 90


# ---------------------------------------------------------------- return API
def test_return_seals_scrap_then_piece_with_a_back_challan(api, session, shop_id, karigar_id):
    code = _issued(api, shop_id, karigar_id)
    r = _return(api, code, piece=18600, scrap=700)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["status"] == "returned" and [e["kind"] for e in out["entries"]] == ["RETURN_SCRAP", "RETURN_PIECE"]
    assert out["challan"]["direction"] == "back"
    b = out["assessment"]["balance"]
    assert b["issued"] == 18320 and b["piece"] + b["scrap"] + b["observed_loss"] == b["issued"]
    c = session.get(Challan, uuid.UUID(out["challan"]["id"]))
    assert "scrap" in str(c.payload).lower()                          # scrap travels on the same challan


def test_return_is_idempotent_and_needs_gold_out(api, shop_id, karigar_id):
    code = _issued(api, shop_id, karigar_id)
    cid = str(uuid.uuid4())
    first = _return(api, code, 18800, cid=cid).json()
    again = _return(api, code, 18800, cid=cid).json()
    assert again["duplicate"] and again["entries"][0]["seq"] == first["entries"][0]["seq"]
    assert _return(api, code, 18800).status_code == 409                # already returned
    due = (date.today() + timedelta(days=6)).isoformat()
    draft = api.post("/api/orders", json={"shop_id": str(shop_id), "karigar_id": str(karigar_id),
                                          "process": "casting", "due_date": due, "occasion_date": due}).json()
    assert _return(api, draft["code"], 1000).status_code == 409        # nothing was issued


def test_heavier_return_is_flagged_not_blocked(api, shop_id, karigar_id):
    code = _issued(api, shop_id, karigar_id, mg=10000)
    r = _return(api, code, 10300).json()
    assert "returned_more_than_issued" in r["flags"]


# ---------------------------------------------------------------- flags
def test_flags_outside_range_and_above_allowance(api, session, shop_id, karigar_id):
    session.add(Terms(id=uuid.uuid4(), shop_id=shop_id, karigar_id=karigar_id, process="casting",
                      wastage_allowance_ppt=15, sweepings_owner="karigar"))
    session.commit()
    normal = _issued(api, shop_id, karigar_id, mg=20000, process="casting")
    a = _return(api, normal, 19200, scrap=400).json()["assessment"]          # 2.0 %: in range, above 1.5 %
    assert a["flags"] == ["above_allowance"]
    heavy = _issued(api, shop_id, karigar_id, mg=20000, process="casting")
    a = _return(api, heavy, 17600, scrap=400).json()["assessment"]           # 10 %: far outside
    assert a["flags"] == ["outside_usual_range"]


# ---------------------------------------------------------------- explainer
def test_explainer_falls_back_to_a_neutral_template(api, session, shop_id, karigar_id):
    code = _issued(api, shop_id, karigar_id, mg=20000, process="casting")
    _return(api, code, 17600, scrap=400)
    for lang in ("en", "hi", "bn", "kn"):
        out = api.get(f"/api/orders/{code}/wastage?lang={lang}").json()
        assert out["mode"] == "fallback" and out["assessment"]["flags"] == ["outside_usual_range"]
        assert not wx.check({"explanation": out["explanation"], "next_step": out["next_step"]}, out["facts"])
    again = api.get(f"/api/orders/{code}/wastage?lang=en").json()
    assert again["cached"] is True


def test_guard_rejects_blame_invented_numbers_and_wrong_script():
    f = {"language": "hi", "order_code": "A-1", "issued_g": "20.000", "wastage_pct": "10.0", "usual_low_pct": "1.0",
         "usual_high_pct": "4.0", "flags": ["outside_usual_range"]}
    assert any("blame" in p for p in wx.check({"explanation": "यह चोरी है 20.000 4.0", "next_step": "x"}, f))
    assert any("2.5" in p for p in wx.check({"explanation": "सोना 20.000 ग्राम, 2.5% 4.0", "next_step": "ठीक"}, f))
    assert any("script" in p for p in wx.check({"explanation": "It lost 20.000 g, range 4.0", "next_step": "ok"}, f))
    assert not wx.check({"explanation": "A-1: 20.000 ग्राम दिया, 10.0% घटा, सीमा 1.0-4.0% से बाहर।",
                         "next_step": "झाड़न तौलें।"}, f)


def test_timeline_tells_the_order_story(api, shop_id, karigar_id):
    code = _issued(api, shop_id, karigar_id)
    _return(api, code, 18600, scrap=700)
    api.get(f"/api/orders/{code}/wastage?lang=en")
    kinds = [i["kind"] for i in api.get(f"/api/orders/{code}/timeline").json()["items"]]
    assert "created" in kinds and "issue" in kinds and "return_piece" in kinds and "return_scrap" in kinds
    assert kinds.count("challan") == 2 and "agent_wastage" in kinds


def test_assessment_only_skips_the_agent(api, session, shop_id, karigar_id):
    """explain=false (live preview, gauge): balance, range and flags with no agent run and no Lyzr call."""
    code = _issued(api, shop_id, karigar_id, mg=20000, process="casting")
    before = session.query(AgentRun).count()
    out = api.get(f"/api/orders/{code}/wastage?explain=false").json()          # still out: range, nothing back yet
    assert set(out) == {"order_code", "assessment"} and out["assessment"]["returned"] is False
    assert out["assessment"]["range"]["high_ppt"] > 0
    _return(api, code, 17600, scrap=400)
    out = api.get(f"/api/orders/{code}/wastage?explain=false").json()
    assert out["assessment"]["flags"] == ["outside_usual_range"]
    session.expire_all()
    assert session.query(AgentRun).count() == before                           # no explainer run was logged
