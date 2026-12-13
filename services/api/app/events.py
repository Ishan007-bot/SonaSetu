"""In-process event bus (build.md 7.5) and the Control Room stream feed (build.md 8, M7).

publish()              runs handlers now (inside the caller's transaction, e.g. while a ledger entry is
                       being appended).
publish_after_commit() queues a JSON-safe event on the SQLAlchemy session and publishes it only when that
                       session commits, so an agent woken by "ledger.committed" never reads a row that a
                       rollback later removes. A rollback drops the queued events.
"""
import logging
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from sqlalchemy import event
from sqlalchemy.orm import Session

log = logging.getLogger(__name__)
Handler = Callable[[str, Any], None]
_subscribers: dict[str, list[Handler]] = defaultdict(list)
_KEY = "sonasetu_pending_events"


def subscribe(topic: str, handler: Handler) -> None:
    """Subscribe to one topic, or to every topic with "*"."""
    _subscribers[topic].append(handler)


def unsubscribe(topic: str, handler: Handler) -> None:
    if handler in _subscribers[topic]:
        _subscribers[topic].remove(handler)


def publish(topic: str, payload: Any) -> None:
    for handler in [*_subscribers[topic], *_subscribers["*"]]:
        try:
            handler(topic, payload)
        except Exception:  # a broken subscriber must never break a ledger write
            log.exception("event handler failed for %s", topic)


def publish_after_commit(session: Session, topic: str, payload: dict) -> None:
    session.info.setdefault(_KEY, []).append((topic, payload))


@event.listens_for(Session, "after_commit")
def _flush_events(session: Session) -> None:
    pending = session.info.pop(_KEY, [])
    for topic, payload in pending:
        publish(topic, payload)


@event.listens_for(Session, "after_rollback")
def _drop_events(session: Session) -> None:
    session.info.pop(_KEY, None)
