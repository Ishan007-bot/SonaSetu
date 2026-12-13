"""Tool API for the Lyzr Order Agent (build.md 7.2; documented in lyzr/tools_openapi.yaml).

Lyzr calls these over HTTPS with the X-Tools-Key header once the API has a public URL. Every call takes
run_id, is written to agent_steps and appears on the Control Room. Read or propose only: no approve, pay,
edit or delete endpoint exists.
"""
import secrets
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agents import tools
from app.config import settings
from app.db import get_session

router = APIRouter(prefix="/tools", tags=["tools"])


def require_tools_key(x_tools_key: str = Header(default="")) -> None:
    want = settings.TOOLS_API_KEY.strip()
    if not want or want == "change-me-long-random":
        raise HTTPException(status_code=503, detail="TOOLS_API_KEY is not set")
    if not secrets.compare_digest(x_tools_key, want):
        raise HTTPException(status_code=401, detail="bad X-Tools-Key")


class ToolBody(BaseModel):
    run_id: str | None = None
    order_code: str | None = None
    model_config = {"extra": "allow"}


def _do(session: Session, name: str, run_id: str | None, args: dict) -> dict:
    return tools.call(session, run_id, name, {k: v for k, v in args.items() if v is not None}, mode="live")


D = [Depends(require_tools_key)]


@router.get("/orders/{code}", dependencies=D)
def get_order(code: str, run_id: str | None = None, session: Session = Depends(get_session)):
    return _do(session, "get_order", run_id, {"order_code": code})


@router.get("/orders/{code}/ledger", dependencies=D)
def get_ledger(code: str, run_id: str | None = None, session: Session = Depends(get_session)):
    return _do(session, "get_ledger", run_id, {"order_code": code})


@router.get("/karigars/{karigar_id}/load", dependencies=D)
def get_karigar_load(karigar_id: uuid.UUID, run_id: str | None = None, session: Session = Depends(get_session)):
    return _do(session, "get_karigar_load", run_id, {"karigar_id": str(karigar_id)})


@router.get("/terms", dependencies=D)
def get_terms(shop: str | None = None, karigar: str | None = None, process: str | None = None,
              run_id: str | None = None, session: Session = Depends(get_session)):
    return _do(session, "get_terms", run_id, {"shop_id": shop, "karigar_id": karigar, "process": process})


def _post(name: str):
    def handler(body: ToolBody, session: Session = Depends(get_session)):
        args = body.model_dump(exclude={"run_id"})
        return _do(session, name, body.run_id, args)
    handler.__name__ = name
    return handler


for path, name in (("/messages", "send_message"), ("/followups", "schedule_followup"),
                   ("/proposals/reassign", "propose_reassignment"), ("/challans/request", "request_challan"),
                   ("/settlements/compute", "compute_settlement"), ("/settlements/propose", "propose_settlement"),
                   ("/handoffs", "handoff_to_cafe")):
    router.add_api_route(path, _post(name), methods=["POST"], dependencies=D, name=name)
