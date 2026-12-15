"""Create or update SonaSetu's Lyzr agents from lyzr/agents/*.json (build.md 7.1, step 6).

    docker compose exec api python -m lyzr.provision voice_intent        # one agent
    docker compose exec api python -m lyzr.provision                     # every agent config present

For each agent: create it (POST /v3/agents/) or update it (PUT /v3/agents/{id}) when lyzr/agents/ids.json
already has its id. Models in "model_candidates" are tried in order; the first one that answers the config's
own example with JSON that passes our contract is kept. The result goes to lyzr/agents/ids.json (read by
app/agents/registry.py) and lyzr/agents/provisioned.json (model, format, time). Putting the id in .env
(LYZR_AGENT_VOICE_INTENT=...) overrides the file.
"""
from __future__ import annotations

import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import httpx

from app.agents import lyzr_client
from app.agents.contracts import OrderTurn, SettlementReasons, ComplianceCheck, SlipFields, VoiceIntent, WastageExplanation
from app.config import settings

HERE = Path(__file__).parent / "agents"
IDS = HERE / "ids.json"
META = HERE / "provisioned.json"
CONTRACTS = {"voice_intent": VoiceIntent, "order": OrderTurn, "wastage_explainer": WastageExplanation,
             "slip_reader": SlipFields, "settlement": SettlementReasons, "compliance": ComplianceCheck}
AGENT_FIELDS = ("name", "description", "agent_role", "agent_goal", "agent_instructions", "examples",
                "provider_id", "llm_credential_id", "temperature", "top_p", "response_format", "features",
                "tools", "store_messages", "max_iterations")


def _load(p: Path) -> dict:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save(p: Path, data: dict) -> None:
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _smoke(http: httpx.Client, agent_id: str, cfg: dict) -> tuple[bool, str]:
    """Ask the agent its own example and check the answer against our contract."""
    example = cfg.get("examples", "")
    if "INPUT " not in example:
        return True, "no example to test"
    msg = example.split("INPUT ", 1)[1].split("\nOUTPUT", 1)[0].strip()
    r = http.post(f"{settings.LYZR_BASE_URL.rstrip('/')}{lyzr_client.CHAT_PATH}",
                  json={"agent_id": agent_id, "session_id": f"provision-{uuid.uuid4().hex[:8]}",
                        "user_id": "sonasetu:provision", "message": msg}, timeout=40)
    if r.status_code != 200:
        return False, f"chat {r.status_code}: {r.text[:200]}"
    text = r.json().get("response", "")
    try:
        data = lyzr_client.extract_json(text)
        contract = CONTRACTS.get(cfg["key"])
        if contract:
            contract.model_validate(data)
    except Exception as e:  # noqa: BLE001
        return False, f"answer did not pass the contract: {e}; got {text[:200]!r}"
    return True, text[:200]


def provision(key: str, http: httpx.Client) -> dict:
    cfg = _load(HERE / f"{key}.json")
    if not cfg:
        raise SystemExit(f"lyzr/agents/{key}.json not found")
    ids = _load(IDS)
    base = settings.LYZR_BASE_URL.rstrip("/")
    body = {k: cfg[k] for k in AGENT_FIELDS if k in cfg}
    tried = []
    for model in cfg.get("model_candidates") or [cfg.get("model")]:
        for fmt in (cfg.get("response_format"), {"type": "text"}):
            body.update(model=model, response_format=fmt)
            agent_id = ids.get(key)
            if agent_id:
                r = http.put(f"{base}/v3/agents/{agent_id}", json=body, timeout=40)
                if r.status_code == 404:                     # deleted in Studio: create again
                    agent_id = None
            if not agent_id:
                r = http.post(f"{base}/v3/agents/", json=body, timeout=40)
                if r.status_code == 200:
                    agent_id = r.json().get("agent_id") or r.json().get("_id")
            if r.status_code != 200 or not agent_id:
                tried.append(f"{model}/{fmt.get('type')}: {r.status_code} {r.text[:160]}")
                continue
            ids[key] = agent_id
            _save(IDS, ids)
            time.sleep(1)
            ok, note = _smoke(http, agent_id, cfg)
            tried.append(f"{model}/{fmt.get('type')}: {'ok' if ok else note}")
            if ok:
                meta = _load(META)
                meta[key] = {"agent_id": agent_id, "model": model, "response_format": fmt,
                             "provisioned_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                             "smoke_answer": note}
                _save(META, meta)
                return {"key": key, "agent_id": agent_id, "model": model, "response_format": fmt, "tried": tried}
    raise SystemExit(f"{key}: no model worked:\n  " + "\n  ".join(tried))


def main(argv: list[str]) -> None:
    key = settings.LYZR_API_KEY.strip()
    if not key:
        raise SystemExit("LYZR_API_KEY is empty in .env")
    keys = argv or sorted(p.stem for p in HERE.glob("*.json") if p.stem not in ("ids", "provisioned"))
    with httpx.Client(headers={"x-api-key": key, "Content-Type": "application/json"}) as http:
        for k in keys:
            res = provision(k, http)
            print(f"{k}: agent {res['agent_id']} on {res['model']} ({res['response_format'].get('type')})")
            for t in res["tried"]:
                print("   ", t)
            print(f"    .env (optional): LYZR_AGENT_{k.upper()}={res['agent_id']}")


if __name__ == "__main__":
    main(sys.argv[1:])
