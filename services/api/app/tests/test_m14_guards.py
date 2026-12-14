"""M14: the rules-only demo-safe mode, and tests for the two faults the M13 live eval found
(a skipped settlement after a return; a delay note pinned on an order already back)."""
import uuid

import httpx
import pytest
from sqlalchemy import select

from app.agents import lyzr_client, order_agent, runner
from app.agents import voice_intent as vi
from app.agents.lyzr_client import AgentResult
from app.config import settings
from app.models import Message, Order, Settlement

from .test_agents import _issue, _new_order
from .test_settlement import terms  # noqa: F401 - fixture


@pytest.fixture(autouse=True)
def _quiet(monkeypatch, tmp_path):
    runner.configure(enabled=False)
    monkeypatch.setattr(settings, "STORAGE_DIR", str(tmp_path))
    monkeypatch.setattr(settings, "DEMO_SAFE_MODE", "auto")


def _return(api, code):
    r = api.post(f"/api/orders/{code}/return", json={
        "client_uuid": str(uuid.uuid4()), "client_created_at": "2026-12-14T10:00:00+05:30",
        "piece": {"gross_mg": 18600, "purity_ppt": 916}, "scrap": {"gross_mg": 250, "purity_ppt": 916}})
    assert r.status_code < 300, r.text


def test_rules_only_mode_never_calls_lyzr(monkeypatch):
    monkeypatch.setattr(settings, "LYZR_API_KEY", "a-key")
    monkeypatch.setattr(settings, "DEMO_SAFE_MODE", "fallback")

    def boom(*a, **k):
        raise AssertionError("no network call in rules-only mode")
    monkeypatch.setattr(httpx.Client, "post", boom)
    r = lyzr_client.chat("order", {"x": 1}, session_id="s", user_id="u", contract=None, fallback=lambda m: {"ok": 1})
    assert r.mode == "fallback" and r.data == {"ok": 1} and "rules only" in r.error


def test_mode_toggle_accepts_rules_only(api, monkeypatch):
    monkeypatch.setattr(settings, "ADMIN_KEY", "a" * 24)
    r = api.post("/api/control-room/mode", json={"mode": "fallback"}, headers={"X-Admin-Key": "a" * 24})
    assert r.status_code == 200 and api.get("/api/control-room/mode").json()["mode"] == "fallback"
    assert "fallback" in api.get("/api/control-room/mode").json()["modes"]


def test_return_without_the_agent_proposing_still_puts_the_settlement_up(api, session, shop_id, karigar_id, monkeypatch, terms):
    o = _new_order(api, shop_id, karigar_id)
    _issue(api, o["code"], mg=20000)
    _return(api, o["code"])
    # a live agent that reads the order and stops, never calling propose_settlement (seen in the M13 live eval)
    turns = iter([{"tool_calls": [{"tool": "get_order", "args": {"order_code": o["code"]}, "why": "read"}], "final": None},
                  {"tool_calls": [], "final": {"summary": "done", "actions": [], "next_check_hours": 24, "needs_human": False}}])
    def chat(agent_key, message, *, fallback, **k):
        if agent_key == "order":
            return AgentResult(next(turns), mode="live", latency_ms=5)
        return AgentResult(fallback(message), mode="fallback")      # the Settlement Agent words it from rules
    monkeypatch.setattr(lyzr_client, "chat", chat)
    order = session.scalar(select(Order).where(Order.code == o["code"]))
    out = order_agent.run(session, "ledger.RETURN_PIECE", order.id)
    guarded = [c for c in out["calls"] if c["tool"] == "propose_settlement"]
    assert len(guarded) == 1 and guarded[0]["result"]["ok"]
    session.expire_all()
    s = session.scalar(select(Settlement).where(Settlement.order_id == order.id))
    assert s is not None and s.status == "pending_approval"


def test_delay_note_goes_to_the_only_open_order(api, session, shop_id, karigar_id, monkeypatch):
    monkeypatch.setattr(settings, "LYZR_API_KEY", "")
    back = _new_order(api, shop_id, karigar_id)
    _issue(api, back["code"], mg=20000)
    _return(api, back["code"])
    # close any other open orders this karigar has in the test database, so exactly one is out
    for other in session.scalars(select(Order).where(Order.karigar_id == karigar_id, Order.status.in_(("issued", "in_progress")))):
        other.status = "returned"
    session.commit()
    out_ = _new_order(api, shop_id, karigar_id)
    _issue(api, out_["code"])
    real = vi.understand

    def pins_the_old_order(*a, **k):                     # the live model attributing "3 more days" to the returned order
        u = real(*a, **k)
        u["intent"] = {**u["intent"], "intent": "report_delay", "order_code": back["code"], "delay_days": 3}
        return u
    monkeypatch.setattr(vi, "understand", pins_the_old_order)
    r = api.post(f"/api/karigar-sim/{karigar_id}/inbound", data={"text": "तीन दिन और लगेंगे", "lang": "hi"})
    assert r.status_code < 300, r.text
    session.expire_all()
    open_id = session.scalar(select(Order.id).where(Order.code == out_["code"]))
    told = session.scalars(select(Message).where(Message.to_party == "jeweller", Message.order_id == open_id,
                                                 Message.template.like("jeweller_delay%"))).all()
    assert told, "the jeweller is told about the order that is actually out"
