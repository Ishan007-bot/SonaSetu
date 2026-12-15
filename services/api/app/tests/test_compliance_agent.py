"""Compliance Agent (build.md 5.6, 5.7, 7.4): facts by code, rule citations, the guard, the handoff and the API."""
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.agents import compliance_agent as ca
from app.agents import lyzr_client, runner, tools
from app.agents.lyzr_client import AgentResult
from app.config import settings
from app.models import AgentRun, Challan, Order

from .test_agents import _issue, _new_order


@pytest.fixture(autouse=True)
def _rules(monkeypatch, tmp_path):
    runner.configure(enabled=False)
    monkeypatch.setattr(settings, "LYZR_API_KEY", "")
    monkeypatch.setattr(settings, "DEMO_SAFE_MODE", "auto")
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))


def _challan(api, session, shop_id, karigar_id):
    o = _new_order(api, shop_id, karigar_id)
    _issue(api, o["code"])
    order = session.scalar(select(Order).where(Order.code == o["code"]))
    return session.scalar(select(Challan).where(Challan.order_id == order.id, Challan.direction == "out"))


def test_facts_remind_of_the_one_year_return_and_itc04(api, session, shop_id, karigar_id):
    c = _challan(api, session, shop_id, karigar_id)
    f = ca.facts(session, c)
    codes = [r["code"] for r in f["reminders"]]
    assert codes == ["RETURN_BY", "ITC04_DUE"]
    assert f["reminders"][0]["date"] == (c.date + timedelta(days=365)).isoformat()
    assert {"S143", "ITC04"} <= set(f["rules"]) and "one year" in f["rules"]["S143"]["text"]   # text from the KB
    # a year later, still not back: an S143 issue, not only a reminder
    late = ca.facts(session, c, today=c.date + timedelta(days=400))
    assert [i["rule"] for i in late["issues"]].count("S143") == 1
    assert [i for i in late["issues"] if i["rule"] != "S143"] == f["issues"]       # the Rule 55 gaps are unchanged


def test_guard_rejects_dropped_or_invented_issues_gstins_and_numbers(api, session, shop_id, karigar_id):
    c = _challan(api, session, shop_id, karigar_id)
    f = ca.facts(session, c)
    f["issues"] = [{"field": "job worker address", "problem": "missing", "rule": "R55"}]
    f["rules"]["R55"] = {"cite": ca.RULES["R55"], "text": "..."}
    good = ca.fallback(f)
    assert ca.check(good, f) == []
    assert ca.check({**good, "issues": []}, f)                                        # dropped the issue
    assert ca.check({**good, "ok": True}, f)                                          # ok with an issue open
    filled = {**good, "issues": [{**good["issues"][0], "problem": "use 29ABCDE1234F1Z5"}]}
    assert any("GSTIN" in p for p in ca.check(filled, f))                             # never fills a value
    made_up = {**good, "reminders": good["reminders"][:1] + ["File by 2031-01-09."]}
    assert any("number" in p for p in ca.check(made_up, f))
    assert any("rule" in p for p in ca.check({**good, "issues": [{**good["issues"][0], "rule": "Rule 138"}]}, f))


def test_live_answer_failing_the_guard_falls_back(api, session, shop_id, karigar_id, monkeypatch):
    c = _challan(api, session, shop_id, karigar_id)
    monkeypatch.setattr(lyzr_client, "chat", lambda *a, **k: AgentResult(
        {"ok": False, "issues": [{"field": "invented", "problem": "x", "rule": "R55"}], "reminders": []}, mode="live"))
    out = ca.run(session, c)
    assert out["mode"] == "fallback" and any("invented" in p for p in out["guard"])
    assert [i["field"] for i in out["issues"]] == [i["field"] for i in ca.facts(session, c)["issues"]]
    run = session.get(AgentRun, uuid.UUID(out["run_id"]))
    assert run.agent == "compliance" and run.output["challan_number"] == c.number


def test_request_challan_hands_off_once_and_the_api_shows_it(api, session, shop_id, karigar_id):
    c = _challan(api, session, shop_id, karigar_id)
    code = session.get(Order, c.order_id).code
    first = tools.request_challan(session, None, {"order_code": code, "kind": "ISSUE"})
    assert first["compliance"]["mode"] == "fallback" and first["compliance"]["reminders"]
    again = tools.request_challan(session, None, {"order_code": code, "kind": "ISSUE"})
    assert again["compliance"]["run_id"] == first["compliance"]["run_id"]          # not checked twice
    rows = api.get("/api/challans", params={"shop_id": str(shop_id), "order_code": code}).json()
    assert rows[0]["compliance"]["run_id"] == first["compliance"]["run_id"]
    r = api.post(f"/api/challans/{c.id}/check")
    assert r.status_code == 200 and r.json()["run_id"] != first["compliance"]["run_id"]
    assert api.get(f"/api/challans/{c.id}").json()["compliance"]["run_id"] == r.json()["run_id"]
