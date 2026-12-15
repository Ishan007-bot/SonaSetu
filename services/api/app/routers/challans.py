"""Challans and ITC-04 (build.md 5.6, 5.7; plan.md /j/compliance)."""
import uuid
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import compliance_agent
from app.db import get_session
from app.domain import challan as ch
from app.domain import itc04
from app.models import Challan, Order, Shop
from app.schemas import ChallanDetailOut, ChallanOut

router = APIRouter(prefix="/api", tags=["compliance"])


def _out(c: Challan, code: str, detail: bool = False, compliance: dict | None = None):
    p = c.payload
    data = dict(
        id=c.id, number=c.number, date=c.date, direction=c.direction, shop_id=c.shop_id, order_id=c.order_id,
        order_code=code, hsn=c.hsn, description=c.description, qty_g=float(c.qty_g), value_paise=c.value_paise,
        fine_mg=p["total_fine_mg"], ledger_seq=p["ledger"]["seq"], missing=ch.missing_fields(p),
        job_worker=p["job_worker"]["name"], job_worker_gstin=p["job_worker"]["gstin"],
        pdf_url=f"/api/challans/{c.id}/pdf", compliance=compliance,
    )
    return ChallanDetailOut(**data, payload=p) if detail else ChallanOut(**data)


@router.get("/challans", response_model=list[ChallanOut])
def list_challans(shop_id: uuid.UUID, order_code: str | None = None, direction: str | None = None,
                  start: date | None = None, end: date | None = None, session: Session = Depends(get_session)):
    q = (select(Challan, Order.code).join(Order, Order.id == Challan.order_id)
         .where(Challan.shop_id == shop_id).order_by(Challan.date.desc(), Challan.number.desc()))
    if order_code:
        q = q.where(Order.code == order_code)
    if direction:
        q = q.where(Challan.direction == direction)
    if start:
        q = q.where(Challan.date >= start)
    if end:
        q = q.where(Challan.date <= end)
    checks = compliance_agent.latest(session, shop_id)
    return [_out(c, code, compliance=checks.get(c.number)) for c, code in session.execute(q)]


def _get(session: Session, challan_id: uuid.UUID) -> tuple[Challan, str]:
    row = session.execute(select(Challan, Order.code).join(Order, Order.id == Challan.order_id)
                          .where(Challan.id == challan_id)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="challan not found")
    return row[0], row[1]


@router.get("/challans/{challan_id}", response_model=ChallanDetailOut)
def get_challan(challan_id: uuid.UUID, session: Session = Depends(get_session)):
    c, code = _get(session, challan_id)
    return _out(c, code, detail=True, compliance=compliance_agent.latest(session, c.shop_id).get(c.number))


@router.post("/challans/{challan_id}/check")
def check_challan(challan_id: uuid.UUID, session: Session = Depends(get_session)):
    """Run the Compliance Agent on this challan now (it also runs when the Order Agent makes a challan)."""
    c, _code = _get(session, challan_id)
    return compliance_agent.run(session, c, trigger="jeweller.check")


@router.get("/challans/{challan_id}/pdf")
def challan_pdf(challan_id: uuid.UUID, download: bool = False, session: Session = Depends(get_session)):
    c, _ = _get(session, challan_id)
    data = ch.pdf_bytes(session, c)
    name = c.number.replace("/", "-") + ".pdf"
    disp = "attachment" if download else "inline"
    return Response(data, media_type="application/pdf",
                    headers={"Content-Disposition": f'{disp}; filename="{name}"', "Cache-Control": "private, max-age=86400"})


def _period(fy: str, period: str):
    try:
        return itc04.period(fy, period)
    except (ValueError, IndexError) as e:
        raise HTTPException(status_code=422, detail=str(e) or "fy must look like 26-27") from None


@router.get("/itc04")
def itc04_preview(shop_id: uuid.UUID, fy: str = Query(pattern=r"^\d{2}-\d{2}$"), period: str = "H1",
                  session: Session = Depends(get_session)):
    """Rows of Table 4 and Table 5A for one period, as the GSTN offline tool lays them out."""
    return itc04.build(session, shop_id, _period(fy, period))


@router.get("/itc04/export")
def itc04_export(shop_id: uuid.UUID, fy: str = Query(pattern=r"^\d{2}-\d{2}$"), period: str = "H1",
                 table: str = Query("zip", pattern="^(zip|4|5a)$"), session: Session = Depends(get_session)):
    shop = session.get(Shop, shop_id)
    if shop is None:
        raise HTTPException(status_code=404, detail="shop not found")
    data = itc04.build(session, shop_id, _period(fy, period))
    stem = f"ITC-04_{period}_{fy}"
    if table == "4":
        body, name, mt = itc04.to_csv(data["table4"]["headers"], data["table4"]["rows"]), f"{stem}_table4.csv", "text/csv"
    elif table == "5a":
        body, name, mt = itc04.to_csv(data["table5a"]["headers"], data["table5a"]["rows"]), f"{stem}_table5a.csv", "text/csv"
    else:
        body, name, mt = itc04.to_zip(data, shop.name), f"{stem}.zip", "application/zip"
    return Response(body, media_type=mt, headers={"Content-Disposition": f'attachment; filename="{name}"'})
