"""Event -> agent wiring (build.md 7.5).

Runs are queued on a small worker pool; a lock per order means two events for one order never race (an issue
and its follow-up run one after the other). Events arrive only after their transaction commits
(events.publish_after_commit), so the agent always reads committed rows.

    order.created                 -> Order Agent
    ledger.committed kind=ISSUE   -> Order Agent (request_challan, send_message, schedule_followup)
    ledger.committed kind=RETURN_*-> Order Agent (the Wastage Explainer joins in M9)
    followup.due (clock, 30 s)    -> Order Agent
"""
from __future__ import annotations

import logging
import threading
import uuid
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy.orm import sessionmaker

from app import events
from app.agents import order_agent

log = logging.getLogger(__name__)

_state = {"factory": None, "sync": False, "enabled": True, "started": False}
_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)
_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="agent")
_stop = threading.Event()
LEDGER_TRIGGERS = {"ISSUE": "ledger.ISSUE", "RETURN_PIECE": "ledger.RETURN_PIECE",
                   "RETURN_SCRAP": "ledger.RETURN_SCRAP"}


def configure(factory: sessionmaker | None = None, *, sync: bool | None = None, enabled: bool | None = None) -> None:
    """Tests run agents inline (sync) against the test database; the app runs them on the pool."""
    if factory is not None:
        _state["factory"] = factory
    if sync is not None:
        _state["sync"] = sync
    if enabled is not None:
        _state["enabled"] = enabled


def _factory() -> sessionmaker:
    if _state["factory"] is None:
        from app.db import SessionLocal
        _state["factory"] = SessionLocal
    return _state["factory"]


def _run(event_type: str, order_id: str, entry_id: int | None) -> None:
    with _locks[order_id]:
        try:
            with _factory()() as session:
                order_agent.run(session, event_type, uuid.UUID(order_id), entry_id=entry_id)
        except Exception:  # noqa: BLE001  (an agent failure must never take the API down)
            log.exception("order agent failed for %s on %s", order_id, event_type)


def submit(event_type: str, order_id: str, entry_id: int | None = None):
    if not _state["enabled"]:
        return None
    if _state["sync"]:
        _run(event_type, order_id, entry_id)
        return None
    return _pool.submit(_run, event_type, order_id, entry_id)


def _on_event(topic: str, payload) -> None:
    if not isinstance(payload, dict):
        return
    if topic == "order.created" and payload.get("order_id"):
        submit("order.created", payload["order_id"])
    elif topic == "ledger.committed" and payload.get("order_id") and payload.get("kind") in LEDGER_TRIGGERS:
        submit(LEDGER_TRIGGERS[payload["kind"]], payload["order_id"], payload.get("id"))


def _clock() -> None:
    while not _stop.wait(30):
        if not _state["enabled"]:
            continue
        try:
            with _factory()() as session:
                for _fid, order_id in order_agent.due_followups(session):
                    submit("followup.due", str(order_id))
        except Exception:  # noqa: BLE001
            log.exception("follow-up clock failed")


def start() -> None:
    """Called once at app start-up."""
    if _state["started"]:
        return
    _state["started"] = True
    events.subscribe("order.created", _on_event)
    events.subscribe("ledger.committed", _on_event)
    threading.Thread(target=_clock, name="followup-clock", daemon=True).start()


def subscribe_only() -> None:
    """Tests: wire the events without the clock thread."""
    if not _state["started"]:
        _state["started"] = True
        events.subscribe("order.created", _on_event)
        events.subscribe("ledger.committed", _on_event)
