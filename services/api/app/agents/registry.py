"""Agent ids (build.md 7.1). The .env value wins; otherwise lyzr/agents/ids.json, written by lyzr/provision.py."""
from __future__ import annotations

import json
from pathlib import Path

from app.config import settings

IDS_FILE = Path("/srv/lyzr/agents/ids.json")
ENV = {
    "order": "LYZR_AGENT_ORDER", "voice_intent": "LYZR_AGENT_VOICE_INTENT",
    "wastage_explainer": "LYZR_AGENT_WASTAGE_EXPLAINER", "slip_reader": "LYZR_AGENT_SLIP_READER",
    "settlement": "LYZR_AGENT_SETTLEMENT", "compliance": "LYZR_AGENT_COMPLIANCE", "cafe": "LYZR_AGENT_CAFE",
}


def _file_ids() -> dict[str, str]:
    try:
        return json.loads(IDS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def agent_id(key: str) -> str | None:
    env = getattr(settings, ENV.get(key, ""), "") or ""
    return env.strip() or _file_ids().get(key) or None


def configured() -> dict[str, bool]:
    return {k: bool(agent_id(k)) for k in ENV}
