"""Refiner page API (plan.md screen 6; build.md 5.4, 6.3 and 8 route /refiner; M10).

Upload the slip (or pick a ready one) -> OCR + Slip Reader -> the fields, with problems named by field -> choose the
karigar and period -> plan (who gets what, before and after) -> confirm: RECOVERY_ALLOC entries on each order's shop
chain and an unattributed row.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import uuid
from datetime import date, datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.agents import slip_reader
from app.config import settings
from app.db import get_session
from app.domain import allocation
from app.models import AgentRun, AgentStep, Photo, RefinerLot

router = APIRouter(prefix="/api/refiner", tags=["refiner"])
SAMPLES = Path("data/synth/refiner_samples")
MAX_BYTES = 12 * 1024 * 1024


def _photo_path(pid: uuid.UUID) -> str:
    return os.path.join(settings.STORAGE_DIR, "slips", f"{pid}.jpg")


def _samples() -> list[dict]:
    p = SAMPLES / "samples.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


@router.get("/samples")
def samples() -> list[dict]:
    """Ready slips for the demo: the hero lot, and one whose arithmetic does not add up."""
    return [{k: s[k] for k in ("id", "title", "note", "karigar_id", "declared_off_platform_mg")}
            | {"image_url": f"/api/refiner/samples/{s['id']}/image"} for s in _samples()]


@router.get("/samples/{sid}/image")
def sample_image(sid: str):
    s = next((s for s in _samples() if s["id"] == sid), None)
    if not s:
        raise HTTPException(404, "no such sample")
    return FileResponse(SAMPLES / s["file"], media_type="image/jpeg")


@router.get("/photos/{photo_id}")
def slip_photo(photo_id: uuid.UUID):
    p = _photo_path(photo_id)
    if not os.path.exists(p):
        raise HTTPException(404, "no such slip photo")
    return FileResponse(p, media_type="image/jpeg")


def _norm(name: str | None) -> list[str]:
    return re.findall(r"[a-z]+", re.sub(r"\(.*?\)", "", (name or "").lower()))


def karigar_list(session: Session) -> list[dict]:
    rows = session.execute(text("""
      SELECT k.id, u.name, k.languages, COUNT(DISTINCT o.shop_id) AS shops, COUNT(o.id) AS orders
      FROM karigars k LEFT JOIN users u ON u.id = k.user_id LEFT JOIN orders o ON o.karigar_id = k.id
      GROUP BY k.id, u.name, k.languages ORDER BY u.name""")).mappings()
    return [{"id": str(r["id"]), "name": r["name"], "languages": r["languages"], "shops": r["shops"],
             "orders": r["orders"]} for r in rows]


def match_karigar(session: Session, customer: str | None) -> dict | None:
    """The karigar the slip is for: every word of the printed name in the karigar's name."""
    want = _norm(customer)
    if not want:
        return None
    best = None
    for k in karigar_list(session):
        have = _norm(k["name"])
        score = sum(w in have for w in want) / len(want)
        if score == 1 and (best is None or k["orders"] > best["orders"]):
            best = k
    return best


@router.get("/karigars")
def karigars(session: Session = Depends(get_session)) -> list[dict]:
    return karigar_list(session)


@router.post("/slips")
async def read_slip(photo: UploadFile | None = File(None), sample_id: str | None = Form(None),
                    session: Session = Depends(get_session)) -> dict:
    """OCR + Slip Reader. Returns the fields, where each came from, the problems by field, and the karigar match."""
    if photo is not None:
        data = await photo.read()
        if len(data) > MAX_BYTES:
            raise HTTPException(413, "photo larger than 12 MB")
    elif sample_id:
        s = next((s for s in _samples() if s["id"] == sample_id), None)
        if not s:
            raise HTTPException(404, "no such sample")
        data = (SAMPLES / s["file"]).read_bytes()
    else:
        raise HTTPException(422, "send a photo or a sample_id")
    pid = uuid.uuid4()
    path = _photo_path(pid)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    session.add(Photo(id=pid, sha256=hashlib.sha256(data).hexdigest(), captured_at=datetime.now(timezone.utc),
                      flags=["refiner_slip"], path=path))
    session.commit()
    try:
        r = await run_in_threadpool(lambda: slip_reader.read_photo(session, data, photo_id=pid))
    except ValueError as e:
        raise HTTPException(422, str(e))
    f = r["fields"]
    k = match_karigar(session, f.get("customer_name"))
    ps = date.fromisoformat(f["period_start"]) if f.get("period_start") else None
    pe = date.fromisoformat(f["period_end"]) if f.get("period_end") else None
    return {"photo_id": str(pid), "image_url": f"/api/refiner/photos/{pid}", "size": r["size"],
            "lines": r["lines"], "ocr_ms": r["ocr_ms"], "fields": f, "source": r["source"], "mode": r["mode"],
            "guard": r["guard"], "run_id": r["run_id"], "error": r["error"],
            "problems": allocation.validate(session, f, period_start=ps, period_end=pe),
            "karigar": k}


class LotIn(BaseModel):
    karigar_id: uuid.UUID
    period_start: date
    period_end: date
    fields: dict
    declared_off_platform_mg: int = Field(default=0, ge=0, le=10_000_000)
    photo_id: uuid.UUID | None = None
    client_uuid: uuid.UUID | None = None
    run_id: uuid.UUID | None = None


def _clean(fields: dict) -> dict:
    f = {k: fields.get(k) for k in slip_reader.FIELDS}
    for k in ("gross_weight_g", "fine_weight_g", "fineness_ppt"):
        if f[k] in ("", None):
            f[k] = None
        else:
            try:
                f[k] = float(f[k])
            except (TypeError, ValueError):
                raise HTTPException(422, f"{k} must be a number")
    for k in ("date", "period_start", "period_end"):
        if f[k]:
            try:
                date.fromisoformat(str(f[k]))
            except ValueError:
                raise HTTPException(422, f"{k} must be a date (YYYY-MM-DD)")
    return f


@router.post("/plan")
def plan(body: LotIn, session: Session = Depends(get_session)) -> dict:
    """What confirming would do, without writing anything."""
    f = _clean(body.fields)
    problems = allocation.validate(session, f, period_start=body.period_start, period_end=body.period_end)
    recovered = round(f["fine_weight_g"] * 1000) if f.get("fine_weight_g") else 0
    p = allocation.plan(session, body.karigar_id, body.period_start, body.period_end, recovered,
                        body.declared_off_platform_mg)
    return {**p, "problems": problems}


@router.post("/lots", status_code=201)
def confirm(body: LotIn, session: Session = Depends(get_session)) -> dict:
    f = _clean(body.fields)
    try:
        lot = allocation.confirm(session, karigar_id=body.karigar_id, fields=f, period_start=body.period_start,
                                 period_end=body.period_end, off_platform_mg=body.declared_off_platform_mg,
                                 photo_id=body.photo_id, client_uuid=body.client_uuid)
    except allocation.LotExists as e:
        session.rollback()
        raise HTTPException(409, str(e))
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, f"lot {f.get('lot_no')} from {f.get('refiner_name')} is already recorded")
    except ValueError as e:
        session.rollback()
        raise HTTPException(422, str(e))
    view = allocation.lot_view(session, lot)
    if body.run_id:                                   # the Slip Reader's run shows in that shop's Control Room
        run = session.get(AgentRun, body.run_id)
        if run is not None and run.agent == "slip_reader":
            top = max(view["orders"], key=lambda o: o["share_mg"], default=None)
            run.shop_id = uuid.UUID(top["shop_id"]) if top else None
            session.add(AgentStep(run_id=run.id, tool="allocation.confirm", args={"lot_no": view["lot_no"]},
                                  result={"allocated_mg": view["allocated_mg"],
                                          "unattributed_mg": view["unattributed_mg"],
                                          "orders": {o["code"]: o["share_mg"] for o in view["orders"]}}))
            session.commit()
    return view


@router.get("/lots")
def lots(session: Session = Depends(get_session)) -> list[dict]:
    rows = list(session.scalars(select(RefinerLot).order_by(RefinerLot.created_at.desc()).limit(50)))
    return [allocation.lot_view(session, r) for r in rows]


@router.get("/lots/{lot_id}")
def lot(lot_id: uuid.UUID, session: Session = Depends(get_session)) -> dict:
    r = session.get(RefinerLot, lot_id)
    if r is None:
        raise HTTPException(404, "no such lot")
    return allocation.lot_view(session, r)
