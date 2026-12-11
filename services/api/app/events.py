"""In-process event bus. The SSE stream for the Control Room is added in M7."""
import logging
from collections import defaultdict
from collections.abc import Callable
from typing import Any

log = logging.getLogger(__name__)
Handler = Callable[[str, Any], None]
_subscribers: dict[str, list[Handler]] = defaultdict(list)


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
