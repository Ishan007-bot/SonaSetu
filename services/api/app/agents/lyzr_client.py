"""Lyzr chat with timeout, one repair retry, replay and fallback (build.md 7.3).

The answer is always one of three modes, shown on every run and never hidden:
  live      Lyzr answered and the answer passed its contract
  fallback  Lyzr was unreachable, slow, unconfigured or kept breaking the contract: rule-based code answered
  fallback  DEMO_SAFE_MODE=fallback (or no key / no agent id / a failed call): the rule-based answer
  replay    DEMO_SAFE_MODE=replay: a recorded live answer (or the fallback when none was recorded)
"""
from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import httpx
from pydantic import BaseModel, ValidationError

from app.agents import registry, replay
from app.config import settings

log = logging.getLogger(__name__)
CHAT_PATH = "/v3/inference/chat/"          # from the agent's API tab in Lyzr Studio (checked 2026-12-13)


@dataclass
class AgentResult:
    data: dict
    mode: str                                # live | fallback | replay
    latency_ms: int = 0
    attempts: int = 0
    error: str | None = None
    raw: str | None = None
    trace: list[dict] = field(default_factory=list)


def extract_json(text: str) -> dict:
    """The first complete JSON object in the text (models sometimes wrap it in prose or ```json fences)."""
    start = text.find("{")
    while start != -1:
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            c = text[i]
            if in_str:
                esc = (c == "\\") and not esc
                if c == '"' and not esc:
                    in_str = False
                continue
            if c == '"':
                in_str = True
            elif c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[start:i + 1])
                    except ValueError:
                        break
        start = text.find("{", start + 1)
    raise ValueError("no JSON object in the answer")


def chat(agent_key: str, message: dict, *, session_id: str, user_id: str, contract: type[BaseModel] | None,
         fallback: Callable[[dict], dict], client: httpx.Client | None = None,
         replay_input: dict | None = None) -> AgentResult:
    """replay_input: what the replay store is keyed on, when the message itself carries ids or timestamps
    that change every run (the Order Agent's tool results)."""
    t0 = time.perf_counter()
    rkey = replay_input if replay_input is not None else message
    ms = lambda: int((time.perf_counter() - t0) * 1000)  # noqa: E731
    mode_setting = (settings.DEMO_SAFE_MODE or "auto").lower()

    if mode_setting == "replay":
        hit = replay.get(agent_key, rkey)
        return AgentResult(hit if hit is not None else fallback(message), mode="replay", latency_ms=ms(),
                           error=None if hit is not None else "nothing recorded for this input; rule-based answer")

    if mode_setting == "fallback":
        return AgentResult(fallback(message), mode="fallback", latency_ms=ms(), error="demo-safe mode: rules only")

    agent = registry.agent_id(agent_key)
    key = settings.LYZR_API_KEY.strip()
    if not agent or not key:
        why = "no Lyzr API key" if not key else f"no Lyzr agent id for {agent_key} (run lyzr/provision.py)"
        return AgentResult(fallback(message), mode="fallback", latency_ms=ms(), error=why)

    body = {"agent_id": agent, "session_id": session_id, "user_id": user_id,
            "message": json.dumps(message, ensure_ascii=False)}
    own = client is None
    client = client or httpx.Client(timeout=settings.LYZR_TIMEOUT_S)
    error, raw, trace = None, None, []
    try:
        for attempt in range(1, 3):
            try:
                r = client.post(f"{settings.LYZR_BASE_URL.rstrip('/')}{CHAT_PATH}", json=body,
                                headers={"x-api-key": key, "Content-Type": "application/json"})
                r.raise_for_status()
                raw = r.json().get("response", "")
                data = extract_json(raw) if contract else {"text": raw}
                if contract:
                    data = contract.model_validate(data).model_dump()
                trace.append({"attempt": attempt, "ok": True, "ms": ms()})
                if mode_setting != "off":
                    replay.record(agent_key, rkey, data)
                return AgentResult(data, mode="live", latency_ms=ms(), attempts=attempt, raw=raw, trace=trace)
            except (ValidationError, ValueError) as e:
                problems = e.errors()[:3] if isinstance(e, ValidationError) else str(e)
                error = f"answer broke the contract: {problems}"
                trace.append({"attempt": attempt, "ok": False, "error": error[:300], "ms": ms()})
                body["message"] = json.dumps({**message, "_fix": f"Return valid JSON only, matching the schema. "
                                                                   f"Problem: {problems}"}, ensure_ascii=False,
                                             default=str)
            except httpx.HTTPStatusError as e:
                error = f"Lyzr returned {e.response.status_code}: {e.response.text[:200]}"
                trace.append({"attempt": attempt, "ok": False, "error": error, "ms": ms()})
                if e.response.status_code < 500:
                    break
            except httpx.HTTPError as e:
                error = f"Lyzr unreachable: {type(e).__name__}"
                trace.append({"attempt": attempt, "ok": False, "error": error, "ms": ms()})
                break
    finally:
        if own:
            client.close()
    log.warning("lyzr %s fell back: %s", agent_key, error)
    return AgentResult(fallback(message), mode="fallback", latency_ms=ms(), attempts=len(trace), error=error,
                       raw=raw, trace=trace)
