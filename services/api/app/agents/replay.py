"""Recorded agent answers for demo-safe mode (build.md 7.3, 12).

Every live answer is stored under a key made from the agent and its input. DEMO_SAFE_MODE=replay then answers
from this store without calling out; an input never seen before falls through to the rule-based fallback.
"""
from __future__ import annotations

import hashlib
import json
import threading
from pathlib import Path

from app.config import settings

_lock = threading.Lock()
VOLATILE = {"run_id", "session_id", "now", "_fix"}


def _path(agent: str) -> Path:
    return Path(settings.STORAGE_DIR) / "replay" / f"{agent}.json"


def key(message: dict) -> str:
    stable = {k: v for k, v in message.items() if k not in VOLATILE}
    return hashlib.sha256(json.dumps(stable, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:24]


def _load(agent: str) -> dict:
    try:
        return json.loads(_path(agent).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def get(agent: str, message: dict) -> dict | None:
    return _load(agent).get(key(message))


def record(agent: str, message: dict, data: dict) -> None:
    with _lock:
        store = _load(agent)
        store[key(message)] = data
        p = _path(agent)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(store, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(p)


def size(agent: str) -> int:
    return len(_load(agent))
