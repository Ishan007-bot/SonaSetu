"""M7: Tool API, Order Agent loop, event wiring, Control Room (build.md 7.2, 7.5, 15)."""
import uuid
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.agents import lyzr_client, order_agent, runner, tools
from app.agents.lyzr_client import AgentResult
from app.config import settings
from app.models import AgentRun, AgentStep, Challan, Followup, Message, Order


@pytest.fixture
def lyzr_off(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "LYZR_API_KEY", "")
    monkeypatch.setattr(settings, "DEMO_SAFE_MODE", "auto")
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))


@pytest.fixture
def autorun(Session):
    """Agents run inline after commit, against the test database (the app runs them on a pool)."""
    runner.subscribe_only()
    runner.configure(Session, sync=True, enabled=True)
    yield
    runner.configure(enabled=False, sync=False)


@pytest.fixture(autouse=True)
def _agents_off_by_default():
    runner.configure(enabled=False)
    yield


def _new_order(api, shop_id, karigar_id, days=6):
    due = (date.today() + timedelta(days=days)).isoformat()
    return api.post("/api/orders", json={"shop_id": str(shop_id), "karigar_id": str(karigar_id), "process": "filigree",
                                         "due_date": due, "occasion_date": due}).json()


def _issue(api, code, mg=19907):
    r = api.post(f"/api/orders/{code}/issue", json={
        "client_uuid": str(uuid.uuid4()), "client_created_at": "2026-12-13T10:00:00+05:30",
        "gross_mg": mg, "purity_ppt": 916})
    assert r.status_code == 200, r.text
    return r.json()


# ---------------------------------------------------------------- tools
def test_no_tool_can_approve_pay_edit_or_delete():
    names = set(tools.TOOLS)
    assert not any(w in n for n in names for w in ("approve", "pay", "edit", "delete", "update"))
    assert {"request_challan", "send_message", "get_order", "schedule_followup"} <= names


def test_send_message_numbers_come_from_the_ledger(api, session, shop_id, karigar_id):
    o = _new_order(api, shop_id, karigar_id)
    _issue(api, o["code"])
    r = tools.call(session, None, "send_message", {"order_code": o["code"], "to": "karigar", "template": "issue_notice"})
    assert r["ok"] and r["language"] == "bn"                 # the karigar's language
    assert "19.907" in r["text"] and "DC/" in r["text"]       # figures and challan filled in by code
    again = tools.call(session, None, "send_message", {"order_code": o["code"], "to": "karigar",
                                                       "template": "issue_notice"})
    assert not again["ok"] and "12 hours" in again["error"]   # rate limit
    bad = tools.call(session, None, "send_message", {"order_code": o["code"], "to": "jeweller",
                                                     "template": "jeweller_note", "note": "short by 2 grams"})
    assert not bad["ok"] and "numbers" in bad["error"]
    blame = tools.call(session, None, "send_message", {"order_code": o["code"], "to": "jeweller",
                                                       "template": "jeweller_note", "note": "looks like chori"})
    assert not blame["ok"]
    assert session.scalar(select(Message).where(Message.text.contains("chori"))) is None


def test_followups_at_most_one_per_12_hours_and_unknown_tools_refused(api, session, shop_id, karigar_id):
    o = _new_order(api, shop_id, karigar_id)
    assert tools.call(session, None, "schedule_followup", {"order_code": o["code"], "in_hours": 24})["ok"]
    clash = tools.call(session, None, "schedule_followup", {"order_code": o["code"], "in_hours": 30})
    assert not clash["ok"] and "12 hours" in clash["error"]
    assert tools.call(session, None, "schedule_followup", {"order_code": o["code"], "in_hours": 48})["ok"]
    assert not tools.call(session, None, "approve_settlement", {"order_code": o["code"]})["ok"]
    assert not tools.call(session, None, "compute_settlement", {"order_code": o["code"]})["ok"]  # M11


def test_request_challan_is_idempotent(api, session, shop_id, karigar_id):
    o = _new_order(api, shop_id, karigar_id)
    issued = _issue(api, o["code"])
    r = tools.call(session, None, "request_challan", {"order_code": o["code"], "kind": "ISSUE"})
    assert r["ok"] and r["already_existed"] and r["number"] == issued["challan"]["number"]
    n = len(list(session.scalars(select(Challan).where(Challan.order_id == uuid.UUID(o["id"])))))
    assert n == 1


# ---------------------------------------------------------------- the acceptance path (build.md 15, M7)
def test_issue_event_makes_the_agent_request_challan_and_send_message(api, session, shop_id, karigar_id,
                                                                     lyzr_off, autorun):
    o = _new_order(api, shop_id, karigar_id)
    _issue(api, o["code"])
    session.expire_all()
    run = session.scalar(select(AgentRun).where(AgentRun.order_id == uuid.UUID(o["id"]),
                                                AgentRun.trigger == "ledger.ISSUE"))
    assert run is not None and run.status == "done" and run.mode == "fallback" and run.ok
    called = [s.tool for s in session.scalars(select(AgentStep).where(AgentStep.run_id == run.id)
                                              .order_by(AgentStep.id))]
    assert called[:3] == ["get_order", "request_challan", "send_message"]
    assert "schedule_followup" in called
    msg = session.scalar(select(Message).where(Message.order_id == uuid.UUID(o["id"])))
    assert msg.template == "issue_notice" and msg.run_id == run.id
    # order.created ran first and scheduled the due-date check
    created = session.scalar(select(AgentRun).where(AgentRun.order_id == uuid.UUID(o["id"]),
                                                    AgentRun.trigger == "order.created"))
    assert created is not None and created.status == "done"
    snap = api.get(f"/api/control-room/snapshot?shop_id={shop_id}").json()
    assert snap["runs"][0]["trigger"] == "ledger.ISSUE"
    assert [s["tool"] for s in snap["runs"][0]["steps"]][:3] == ["get_order", "request_challan", "send_message"]
    assert snap["messages"][0]["template"] == "issue_notice" and snap["verify"]["ok"]


def test_the_agent_decides_and_code_runs_the_tools(api, session, shop_id, karigar_id, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
    o = _new_order(api, shop_id, karigar_id)
    _issue(api, o["code"])
    code = o["code"]
    turns = iter([
        {"tool_calls": [{"tool": "get_order", "args": {"order_code": code}, "why": "read"}], "final": None},
        {"tool_calls": [{"tool": "request_challan", "args": {"kind": "ISSUE"}, "why": "rule 55"},
                        {"tool": "send_message", "args": {"to": "karigar", "template": "issue_notice"}, "why": "tell"},
                        {"tool": "teleport_gold", "args": {}, "why": "made up"}], "final": None},
        {"tool_calls": [], "final": {"summary": "done", "actions": [], "next_check_hours": 24, "needs_human": False}},
    ])
    seen = []

    def fake_chat(agent_key, message, *, fallback=None, **kw):
        if agent_key != "order":                        # the Compliance Agent is handed the new challan (M14+)
            return AgentResult(fallback(message), mode="fallback", latency_ms=1)
        seen.append(message)
        return AgentResult(next(turns), mode="live", latency_ms=5)
    monkeypatch.setattr(lyzr_client, "chat", fake_chat)
    order = session.scalar(select(Order).where(Order.code == code))
    out = order_agent.run(session, "ledger.ISSUE", order.id)
    assert out["mode"] == "live" and out["final"]["summary"] == "done"
    assert [c["tool"] for c in out["calls"]] == ["get_order", "request_challan", "send_message", "teleport_gold"]
    assert out["calls"][-1]["result"]["ok"] is False and not out["ok"]      # an invented tool is refused, logged
    assert len(seen) == 3 and seen[1]["RESULTS_SO_FAR"][0]["tool"] == "get_order"   # results go back to the agent


def test_lyzr_failing_mid_run_finishes_on_rules(api, session, shop_id, karigar_id, monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
    o = _new_order(api, shop_id, karigar_id)
    _issue(api, o["code"])
    calls = {"n": 0}

    def flaky(agent_key, message, *, fallback, **kw):
        if agent_key != "order":
            return AgentResult(fallback(message), mode="fallback")
        calls["n"] += 1
        if calls["n"] == 1:
            return AgentResult({"tool_calls": [{"tool": "get_order", "args": {}, "why": "read"}], "final": None},
                               mode="live")
        return AgentResult(fallback(message), mode="fallback", error="Lyzr unreachable")
    monkeypatch.setattr(lyzr_client, "chat", flaky)
    order = session.scalar(select(Order).where(Order.code == o["code"]))
    out = order_agent.run(session, "ledger.ISSUE", order.id)
    assert out["mode"] == "fallback" and calls["n"] == 2          # no Lyzr calls after the first failure
    assert [c["tool"] for c in out["calls"]][:3] == ["get_order", "request_challan", "send_message"]


def test_due_followups_fire_once(api, session, shop_id, karigar_id):
    o = _new_order(api, shop_id, karigar_id)
    assert tools.call(session, None, "schedule_followup", {"order_code": o["code"], "in_hours": 1})["ok"]
    from datetime import datetime, timezone
    due = order_agent.due_followups(session, datetime.now(timezone.utc) + timedelta(hours=2))
    assert [oid for _f, oid in due] == [uuid.UUID(o["id"])]
    assert order_agent.due_followups(session, datetime.now(timezone.utc) + timedelta(hours=2)) == []
    assert session.scalar(select(Followup).where(Followup.order_id == uuid.UUID(o["id"]))).done


# ---------------------------------------------------------------- HTTP doors
def test_tool_api_needs_its_key_and_logs_steps(api, session, shop_id, karigar_id, monkeypatch):
    o = _new_order(api, shop_id, karigar_id)
    monkeypatch.setattr(settings, "TOOLS_API_KEY", "")
    assert api.get(f"/tools/orders/{o['code']}").status_code == 503
    monkeypatch.setattr(settings, "TOOLS_API_KEY", "k" * 32)
    assert api.get(f"/tools/orders/{o['code']}", headers={"X-Tools-Key": "nope"}).status_code == 401
    run = AgentRun(id=uuid.uuid4(), agent="order", trigger="test", shop_id=shop_id, status="running")
    session.add(run)
    session.commit()
    r = api.get(f"/tools/orders/{o['code']}?run_id={run.id}", headers={"X-Tools-Key": "k" * 32})
    assert r.status_code == 200 and r.json()["ok"] and r.json()["code"] == o["code"]
    r = api.post("/tools/followups", headers={"X-Tools-Key": "k" * 32},
                 json={"run_id": str(run.id), "order_code": o["code"], "in_hours": 24, "purpose": "check"})
    assert r.json()["ok"]
    session.expire_all()
    assert [s.tool for s in session.scalars(select(AgentStep).where(AgentStep.run_id == run.id).order_by(AgentStep.id))] == \
        ["get_order", "schedule_followup"]


def test_mode_switch_needs_admin(api, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_KEY", "a" * 24)
    monkeypatch.setattr(settings, "DEMO_SAFE_MODE", "auto")
    assert api.post("/api/control-room/mode", json={"mode": "replay"}).status_code == 403
    r = api.post("/api/control-room/mode", json={"mode": "replay"}, headers={"X-Admin-Key": "a" * 24})
    assert r.json()["mode"] == "replay" and api.get("/api/control-room/mode").json()["mode"] == "replay"
    assert api.post("/api/control-room/mode", json={"mode": "chaos"},
                    headers={"X-Admin-Key": "a" * 24}).status_code == 422
