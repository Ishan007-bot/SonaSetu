"""GST delivery challan for job work (build.md 5.6; CGST Rule 55 read with Section 143).

A challan is created by code from a ledger entry: ISSUE -> challan "out" (gold to the karigar),
RETURN_PIECE -> challan "back" (finished article, plus any scrap already returned). Its content is
frozen in `payload` when it is created, like a printed document; the PDF is rendered from that
snapshot, so it never changes if a shop later edits its address.

The Compliance Agent (M7) reads `payload.missing` to tell the jeweller what to fix. It never fills
values itself.
"""
from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta, timezone
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app import gst
from app.config import settings
from app.models import Challan, Karigar, LedgerEntry, Order, Shop, User

IST = timezone(timedelta(hours=5, minutes=30))
TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
TEMPLATE_VERSION = 3       # bump when challan.html changes; stored PDFs are re-rendered


# --- numbering ---------------------------------------------------------------------------------
def financial_year(d: date) -> str:
    """Indian financial year label: 12 Dec 2026 -> '26-27'; 31 Mar 2027 -> '26-27'; 1 Apr 2027 -> '27-28'."""
    start = d.year if d.month >= 4 else d.year - 1
    return f"{start % 100:02d}-{(start + 1) % 100:02d}"


def fy_bounds(fy: str) -> tuple[date, date]:
    """'26-27' -> (2026-04-01, 2027-03-31)."""
    start = 2000 + int(fy[:2])
    return date(start, 4, 1), date(start + 1, 3, 31)


def next_number(session: Session, shop_id: uuid.UUID, d: date) -> str:
    """Next number in the shop's series for d's financial year: DC/26-27/00042.

    Called inside the shop's advisory lock (the same one the ledger takes), so two challans can
    never get the same number, and the series has no gaps within a financial year.
    """
    session.execute(text("SELECT pg_advisory_xact_lock(hashtext(:s))"), {"s": str(shop_id)})
    prefix = f"{gst.CHALLAN_PREFIX}/{financial_year(d)}/"
    last = session.scalar(
        select(Challan.number).where(Challan.shop_id == shop_id, Challan.number.like(prefix + "%"))
        .order_by(Challan.number.desc()).limit(1))
    seq = int(last.rsplit("/", 1)[1]) + 1 if last else 1
    number = f"{prefix}{seq:05d}"
    assert len(number) <= gst.CHALLAN_NUMBER_MAX
    return number


# --- money and weight --------------------------------------------------------------------------
def value_paise(fine_mg: int, rate_paise_per_g: int = gst.DEMO_GOLD_RATE_PAISE_PER_G_FINE) -> int:
    """Value of fine gold in paise, rounded half-even to the paisa."""
    return int((Decimal(fine_mg) * rate_paise_per_g / 1000).quantize(Decimal(1), rounding=ROUND_HALF_EVEN))


def grams(mg: int) -> str:
    return f"{Decimal(mg) / 1000:.3f}"


def rupees(paise: int) -> str:
    """Indian grouping: 2370550 paise -> '23,705.50'."""
    r, p = divmod(paise, 100)
    s = str(r)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups + [tail])
    return f"{s}.{p:02d}"


# --- building a challan ------------------------------------------------------------------------
def _entry_date(e: LedgerEntry) -> date:
    at = e.client_created_at or e.created_at or datetime.now(IST)
    return at.astimezone(IST).date()


def _karigar_name(session: Session, k: Karigar) -> str | None:
    u = session.get(User, k.user_id) if k.user_id else None
    return u.name if u else None


def _party(name, address, gstin, state_code) -> dict:
    gstin = (gstin or "").strip().upper() or None
    state = gst.state_of(gstin) or state_code
    return {"name": name, "address": address, "gstin": gstin, "registered": bool(gstin),
            "state_code": state, "state": gst.state_label(state)}


def missing_fields(p: dict) -> list[str]:
    """Rule 55 fields that are absent or invalid. Never blocks: the challan is still made.

    The principal (jeweller) must be registered; the job worker's GSTIN is needed only "if
    registered", and an unregistered job worker is identified by state instead.
    """
    out: list[str] = []
    s, j = p["principal"], p["job_worker"]
    if not s.get("name"):
        out.append("principal name")
    if not s.get("address"):
        out.append("principal address")
    chk = gst.check_gstin(s.get("gstin"))
    if not chk.ok:
        out.append(f"principal GSTIN ({chk.reason})")
    if not j.get("name"):
        out.append("job worker name")
    if not j.get("address"):
        out.append("job worker address")
    if j.get("gstin") and not gst.check_gstin(j["gstin"]).ok:
        out.append(f"job worker GSTIN ({gst.check_gstin(j['gstin']).reason})")
    if not j.get("gstin") and not j.get("state_code"):
        out.append("job worker state (needed when unregistered)")
    for ln in p["lines"]:
        if not ln.get("hsn"):
            out.append("HSN code")
        if not ln.get("gross_mg"):
            out.append("quantity")
        if ln.get("value_paise") is None:
            out.append("value")
    return out


def _description(direction: str, order: Order, purity: int, kind: str) -> str:
    karat = {916: "22K", 750: "18K", 999: "24K", 995: "24K", 875: "21K", 585: "14K"}.get(purity, f"{purity}")
    if direction == "out":
        return f"Gold {karat} ({purity}) for {gst.PROCESS_NAMES.get(order.process, order.process).lower()}: {order.design or order.code}"
    if kind == "RETURN_SCRAP":
        return f"Gold scrap {karat} ({purity}) from {order.code}"
    return f"Gold jewellery {karat} ({purity}): {order.design or order.code}"


def build_payload(session: Session, entry: LedgerEntry, number: str, d: date) -> dict:
    order = session.get(Order, entry.order_id)
    shop = session.get(Shop, entry.shop_id)
    karigar = session.get(Karigar, order.karigar_id)
    direction = "out" if entry.kind == "ISSUE" else "back"

    sender = _party(shop.name, shop.address, shop.gstin, shop.state_code)
    worker = _party(_karigar_name(session, karigar), karigar.workshop_address, karigar.gstin,
                    karigar.state_code or shop.state_code)
    inter_state = bool(sender["state_code"] and worker["state_code"] and sender["state_code"] != worker["state_code"])

    entries = [entry]
    original = None
    if direction == "back":
        # scrap already handed back for this order travels on the same return challan
        entries += list(session.scalars(select(LedgerEntry).where(
            LedgerEntry.order_id == order.id, LedgerEntry.kind == "RETURN_SCRAP").order_by(LedgerEntry.seq)))
        out = session.scalar(select(Challan).where(Challan.order_id == order.id, Challan.direction == "out")
                             .order_by(Challan.date).limit(1))
        if out is not None:
            original = {"number": out.number, "date": out.date.isoformat()}

    lines = []
    for e in entries:
        hsn = gst.HSN_GOLD if direction == "out" else (gst.HSN_SCRAP if e.kind == "RETURN_SCRAP" else gst.HSN_ARTICLE)
        lines.append({
            "kind": e.kind, "hsn": hsn, "description": _description(direction, order, e.purity_ppt, e.kind),
            "uqc": gst.UQC, "gross_mg": e.gross_mg, "qty_g": grams(e.gross_mg), "purity_ppt": e.purity_ppt,
            "fine_mg": e.fine_mg, "value_paise": value_paise(e.fine_mg), "ledger_seq": e.seq,
        })

    base = settings.PUBLIC_BASE_URL.rstrip("/")
    payload = {
        "number": number, "date": d.isoformat(), "financial_year": financial_year(d), "direction": direction,
        "purpose": ("Inputs sent for job work under Section 143 of the CGST Act, 2017"
                    if direction == "out" else "Goods returned to the principal after job work (Section 143)"),
        "consigner": sender if direction == "out" else worker,
        "consignee": worker if direction == "out" else sender,
        "principal": sender, "job_worker": worker,
        "inter_state": inter_state,
        "place_of_supply": (worker if direction == "out" else sender)["state"] if inter_state else None,
        "order": {"code": order.code, "design": order.design, "process": gst.PROCESS_NAMES.get(order.process, order.process),
                  "pieces": order.pieces, "due_date": order.due_date.isoformat() if order.due_date else None},
        "lines": lines,
        "total_gross_mg": sum(ln["gross_mg"] for ln in lines),
        "total_fine_mg": sum(ln["fine_mg"] for ln in lines),
        "total_value_paise": sum(ln["value_paise"] for ln in lines),
        "gold_rate_paise_per_g_fine": gst.DEMO_GOLD_RATE_PAISE_PER_G_FINE,
        "rate_note": "Value at the demo gold rate set for this prototype; a shop sets the day's rate.",
        "tax": {"applicable_rate_ppt": gst.RATE_GOLD_PPT,
                "charged": False,
                "note": "No tax charged: goods moved for job work under Section 143 are not a supply."},
        "original_challan": original,
        "ledger": {"seq": entry.seq, "hash": entry.hash, "prev_hash": entry.prev_hash,
                   "url": f"{base}/api/ledger/{entry.shop_id}/entries/{entry.seq}?hash={entry.hash}"},
        "synthetic": bool(shop.synthetic),
        "generated_at": datetime.now(IST).isoformat(timespec="seconds"),
    }
    payload["missing"] = missing_fields(payload)
    return payload


def create_for_entry(session: Session, entry: LedgerEntry) -> Challan | None:
    """Make the challan an entry needs (ISSUE or RETURN_PIECE). Idempotent: one per entry."""
    if entry.kind not in ("ISSUE", "RETURN_PIECE") or entry.order_id is None:
        return None
    found = session.scalar(select(Challan).where(Challan.ledger_entry_id == entry.id))
    if found is not None:
        return found
    d = _entry_date(entry)
    number = next_number(session, entry.shop_id, d)
    p = build_payload(session, entry, number, d)
    main = p["lines"][0]
    c = Challan(id=uuid.uuid4(), shop_id=entry.shop_id, order_id=entry.order_id, number=number, date=d,
                direction=p["direction"], hsn=main["hsn"], description=main["description"],
                qty_g=Decimal(p["total_gross_mg"]) / 1000, value_paise=p["total_value_paise"],
                payload=p, ledger_entry_id=entry.id)
    session.add(c)
    session.flush()
    return c


def backfill(session: Session, shop_id: uuid.UUID | None = None) -> list[str]:
    """Create missing challans for existing entries, in ledger order (used by the seed)."""
    q = select(LedgerEntry).where(LedgerEntry.kind.in_(("ISSUE", "RETURN_PIECE")),
                                  LedgerEntry.order_id.is_not(None)).order_by(LedgerEntry.shop_id, LedgerEntry.seq)
    if shop_id:
        q = q.where(LedgerEntry.shop_id == shop_id)
    made = []
    for e in session.scalars(q).all():
        if session.scalar(select(Challan.id).where(Challan.ledger_entry_id == e.id)) is None:
            made.append(create_for_entry(session, e).number)
    return made


# --- PDF ---------------------------------------------------------------------------------------
def _qr_svg(data: str) -> str:
    import segno
    return segno.make(data, error="m").svg_inline(scale=3, dark="#1C1812", light=None, border=0)


def render_html(c: Challan) -> str:
    from jinja2 import Environment, FileSystemLoader, select_autoescape
    env = Environment(loader=FileSystemLoader(TEMPLATES), autoescape=select_autoescape(["html"]))
    env.filters["grams"] = grams
    env.filters["rupees"] = rupees
    p = c.payload
    return env.get_template("challan.html").render(
        c=p, copies=gst.COPIES, qr=_qr_svg(p["ledger"]["url"]), missing=missing_fields(p),
        state_name=gst.STATES.get(p["principal"].get("state_code") or "", "the state"),
        date_text=date.fromisoformat(p["date"]).strftime("%d-%m-%Y"),
        original_date_text=(date.fromisoformat(p["original_challan"]["date"]).strftime("%d-%m-%Y")
                            if p.get("original_challan") else None),
        rate_text=rupees(p["gold_rate_paise_per_g_fine"]),
    )


def pdf_bytes(session: Session, c: Challan) -> bytes:
    """Render once, then serve the stored file (a challan's content never changes)."""
    folder = Path(settings.STORAGE_DIR) / "challans"
    path = folder / f"{c.id}-v{TEMPLATE_VERSION}.pdf"
    if c.pdf_path == str(path) and path.exists():
        return Path(c.pdf_path).read_bytes()
    from weasyprint import HTML
    data = HTML(string=render_html(c), base_url=str(TEMPLATES)).write_pdf()
    folder.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    c.pdf_path = str(path)
    session.commit()
    return data
