"""Refiner allocation (build.md 5.4, plan.md 5; M10).

One refiner lot covers a karigar's work over a period across every jeweller. The recovered fine gold R is shared
across that karigar's orders in the period in proportion to `fine processed x process dust rate`. Each order's share
is capped at its observed loss (still unrecovered), and gold from work the karigar declares outside SonaSetu takes
its own proportional share as "unattributed". Rounding crumbs and any excess over the caps also go to unattributed,
so allocations + unattributed == R exactly, in integer milligrams.
"""
from __future__ import annotations

from dataclasses import dataclass

# How much of the fine gold worked ends up as recoverable dust, per process (parts per million). Filigree (wire
# drawing, soldering, filing) sheds the most; casting and stone setting the least. Only the ratios matter: they
# decide how a lot is shared, never how much is recovered.
DUST_RATE_PPM = {"casting": 15_000, "filigree": 40_000, "stone_setting": 15_000, "chain": 25_000}
OFF_PLATFORM_DUST_PPM = 25_000          # declared outside work: process unknown, a middle rate


@dataclass
class Candidate:
    order_id: str
    weight: int      # fine_processed_mg * dust_rate_ppm (integer)
    cap: int         # observed loss in fine mg (>= 0)


def allocate(recovered_mg: int, cands: list[Candidate], off_platform_weight: int = 0):
    alloc = {c.order_id: 0 for c in cands}
    total_w = sum(c.weight for c in cands) + off_platform_weight
    unattributed = recovered_mg * off_platform_weight // total_w if total_w else recovered_mg
    remaining = recovered_mg - unattributed
    active = [c for c in cands if c.cap > 0 and c.weight > 0]
    while remaining > 0 and active:
        W = sum(c.weight for c in active)
        # orders whose proportional share would exceed their remaining room
        full = [c for c in active if (c.cap - alloc[c.order_id]) * W <= remaining * c.weight]
        if full:
            for c in full:
                give = c.cap - alloc[c.order_id]
                alloc[c.order_id] += give
                remaining -= give
            active = [c for c in active if c not in full]
            continue
        given = 0
        for c in active:
            share = remaining * c.weight // W
            alloc[c.order_id] += share
            given += share
        remaining -= given
        break
    unattributed += remaining          # rounding crumbs and excess go here
    return alloc, unattributed


def weight(fine_processed_mg: int, process: str) -> int:
    return fine_processed_mg * DUST_RATE_PPM.get(process, OFF_PLATFORM_DUST_PPM)


# ================================================================ lots in the database (M10)
import uuid as _uuid                                                    # noqa: E402
from datetime import date, datetime, timezone                         # noqa: E402

from sqlalchemy import text                                           # noqa: E402
from sqlalchemy.orm import Session                                    # noqa: E402

from app import events                                                # noqa: E402
from app.domain import ledger                                         # noqa: E402
from app.models import Allocation, Karigar, Order, RefinerLot, User   # noqa: E402

FINE_TOLERANCE = 0.005          # build.md 6.3: fine ~ gross x fineness / 1000 within 0.5%


class LotExists(Exception):
    pass


def karigar_name(session: Session, karigar_id) -> str | None:
    k = session.get(Karigar, karigar_id)
    u = session.get(User, k.user_id) if k and k.user_id else None
    return u.name if u else None


def candidates(session: Session, karigar_id, start: date, end: date) -> list[dict]:
    """The karigar's orders, at every jeweller, whose finished piece came back in the lot's period."""
    rows = session.execute(text("""
      WITH back AS (
        SELECT DISTINCT l.order_id FROM ledger_entries l JOIN orders o ON o.id = l.order_id
        WHERE o.karigar_id = :k AND l.kind = 'RETURN_PIECE'
          AND (COALESCE(l.client_created_at, l.created_at) AT TIME ZONE 'Asia/Kolkata')::date BETWEEN :a AND :b)
      SELECT o.id, o.code, o.shop_id, s.name AS shop_name, o.process, o.design,
             SUM(l.fine_mg) FILTER (WHERE l.kind = 'ISSUE') AS issued,
             SUM(l.fine_mg) FILTER (WHERE l.kind = 'RETURN_PIECE') AS piece,
             SUM(l.fine_mg) FILTER (WHERE l.kind = 'RETURN_SCRAP') AS scrap,
             SUM(l.fine_mg) FILTER (WHERE l.kind = 'RECOVERY_ALLOC') AS recovered,
             MAX(COALESCE(l.client_created_at, l.created_at)) FILTER (WHERE l.kind = 'RETURN_PIECE') AS returned_at
      FROM back JOIN orders o ON o.id = back.order_id JOIN shops s ON s.id = o.shop_id
      JOIN ledger_entries l ON l.order_id = o.id
      GROUP BY o.id, o.code, o.shop_id, s.name, o.process, o.design
      ORDER BY returned_at"""), {"k": karigar_id, "a": start, "b": end}).mappings()
    out = []
    for r in rows:
        issued, piece, scrap, rec = (int(r[k] or 0) for k in ("issued", "piece", "scrap", "recovered"))
        loss = issued - piece - scrap
        out.append({"order_id": r["id"], "code": r["code"], "shop_id": r["shop_id"], "shop_name": r["shop_name"],
                    "process": r["process"], "design": r["design"], "issued_mg": issued, "observed_loss_mg": loss,
                    "recovered_before_mg": rec, "unexplained_before_mg": loss - rec,
                    "cap_mg": max(loss - rec, 0), "weight": weight(issued, r["process"]),
                    "returned_at": r["returned_at"].isoformat() if r["returned_at"] else None})
    return out


def _ppt(mg: int, issued: int) -> int:
    return round(1000 * mg / issued) if issued else 0


def plan(session: Session, karigar_id, start: date, end: date, recovered_mg: int, off_platform_mg: int = 0) -> dict:
    """What confirming the lot would do: each order's share, its unexplained loss before and after, the rest."""
    cands = candidates(session, karigar_id, start, end)
    off_w = off_platform_mg * OFF_PLATFORM_DUST_PPM
    alloc, unattributed = allocate(recovered_mg, [Candidate(str(c["order_id"]), c["weight"], c["cap_mg"])
                                                  for c in cands], off_w)
    rows = []
    for c in cands:
        share = alloc[str(c["order_id"])]
        after = c["unexplained_before_mg"] - share
        rows.append({**{k: v for k, v in c.items() if k not in ("order_id", "shop_id")},
                     "order_id": str(c["order_id"]), "shop_id": str(c["shop_id"]), "share_mg": share,
                     "unexplained_after_mg": after,
                     "wastage_ppt": _ppt(c["observed_loss_mg"], c["issued_mg"]),
                     "unexplained_before_ppt": _ppt(c["unexplained_before_mg"], c["issued_mg"]),
                     "unexplained_after_ppt": _ppt(after, c["issued_mg"])})
    allocated = sum(r["share_mg"] for r in rows)
    shops = sorted({(r["shop_id"], r["shop_name"]) for r in rows}, key=lambda s: s[1])
    return {"karigar_id": str(karigar_id), "karigar_name": karigar_name(session, karigar_id),
            "period_start": start.isoformat(), "period_end": end.isoformat(),
            "recovered_mg": recovered_mg, "declared_off_platform_mg": off_platform_mg,
            "orders": rows, "shops": [{"id": i, "name": n} for i, n in shops],
            "allocated_mg": allocated, "unattributed_mg": unattributed,
            "sums_exact": allocated + unattributed == recovered_mg}


def validate(session: Session, f: dict, *, period_start: date | None, period_end: date | None,
             exclude_lot=None) -> list[dict]:
    """build.md 6.3: fine ~ gross x fineness / 1000 within 0.5%, the date is in the lot period, the lot number is
    unique. Each problem names the field the refiner page highlights."""
    out = []
    for k, why in (("refiner_name", "refiner name missing"), ("lot_no", "lot number missing"),
                   ("fine_weight_g", "fine gold missing"), ("date", "slip date missing")):
        if f.get(k) in (None, ""):
            out.append({"field": k, "problem": why})
    g, n, fi = f.get("gross_weight_g"), f.get("fineness_ppt"), f.get("fine_weight_g")
    if g and n and fi:
        expect = g * n / 1000
        if abs(expect - fi) > FINE_TOLERANCE * fi:
            out.append({"field": "fine_weight_g", "problem": f"gross {g:.3f} g x {n:g}/1000 = {expect:.3f} g, "
                                                              f"but the slip says {fi:.3f} g (over 0.5% apart)"})
    elif fi and not (g and n):
        out.append({"field": "gross_weight_g" if not g else "fineness_ppt",
                    "problem": "needed to check the fine gold"})
    if f.get("date") and period_start and period_end:
        d = date.fromisoformat(f["date"])
        if not (period_start <= d <= period_end):
            out.append({"field": "date", "problem": f"slip date {d:%d %b %Y} is outside the lot period "
                                                    f"{period_start:%d %b} to {period_end:%d %b %Y}"})
    if period_start and period_end and period_start > period_end:
        out.append({"field": "period_start", "problem": "period starts after it ends"})
    if f.get("refiner_name") and f.get("lot_no"):
        dup = session.execute(text("SELECT id FROM refiner_lots WHERE lower(refiner_name) = lower(:r) "
                                   "AND upper(lot_no) = upper(:l)"), {"r": f["refiner_name"], "l": f["lot_no"]}).first()
        if dup and dup.id != exclude_lot:
            out.append({"field": "lot_no", "problem": f"lot {f['lot_no']} from {f['refiner_name']} is already recorded"})
    return out


def confirm(session: Session, *, karigar_id, fields: dict, period_start: date, period_end: date,
            off_platform_mg: int = 0, photo_id=None, client_uuid=None, synthetic: bool = False) -> RefinerLot:
    """Record the lot and share it out: one RECOVERY_ALLOC entry (purity 1000) per order on its own shop's chain,
    and one allocation row for the unattributed rest. Same client_uuid -> the same lot, written once."""
    if client_uuid:
        same = session.query(RefinerLot).filter(RefinerLot.client_uuid == client_uuid).first()
        if same:
            return same
    problems = validate(session, fields, period_start=period_start, period_end=period_end)
    dup = next((p for p in problems if p["field"] == "lot_no" and "already" in p["problem"]), None)
    if dup:
        raise LotExists(dup["problem"])
    if problems:
        raise ValueError("; ".join(p["problem"] for p in problems))
    recovered = round(float(fields["fine_weight_g"]) * 1000)
    p = plan(session, karigar_id, period_start, period_end, recovered, off_platform_mg)
    lot = RefinerLot(id=_uuid.uuid4(), karigar_id=karigar_id, refiner_name=fields["refiner_name"],
                     lot_no=fields["lot_no"], period_start=period_start, period_end=period_end,
                     dust_gross_mg=round(float(fields["gross_weight_g"]) * 1000) if fields.get("gross_weight_g") else None,
                     recovered_fine_mg=recovered, slip_photo_id=photo_id,
                     declared_off_platform_fine_mg=off_platform_mg, fields=fields, confirmed=True,
                     slip_date=date.fromisoformat(fields["date"]) if fields.get("date") else None,
                     fineness_ppt=fields.get("fineness_ppt"), client_uuid=client_uuid, synthetic=synthetic)
    session.add(lot)
    session.flush()
    now = datetime.now(timezone.utc)
    for r in p["orders"]:
        if r["share_mg"] <= 0:
            continue
        a = Allocation(id=_uuid.uuid4(), lot_id=lot.id, order_id=_uuid.UUID(r["order_id"]), fine_mg=r["share_mg"],
                       unattributed=False, shop_id=_uuid.UUID(r["shop_id"]), weight=r["weight"], cap_mg=r["cap_mg"],
                       unexplained_before_mg=r["unexplained_before_mg"])
        session.add(a)
        session.flush()
        e = ledger.append(session, a.shop_id, kind="RECOVERY_ALLOC", gross_mg=r["share_mg"], purity_ppt=1000,
                          purity_status="verified", order_id=a.order_id, ref_id=a.id, client_created_at=now,
                          synthetic=synthetic)
        a.ledger_entry_id = e.id
    session.add(Allocation(id=_uuid.uuid4(), lot_id=lot.id, order_id=None, fine_mg=p["unattributed_mg"],
                           unattributed=True))
    session.commit()
    summary = {"lot_id": str(lot.id), "lot_no": lot.lot_no, "refiner": lot.refiner_name,
               "karigar": p["karigar_name"], "recovered_mg": recovered, "allocated_mg": p["allocated_mg"],
               "unattributed_mg": p["unattributed_mg"],
               "orders": [{"code": r["code"], "shop_id": r["shop_id"], "share_mg": r["share_mg"],
                           "unexplained_after_ppt": r["unexplained_after_ppt"]} for r in p["orders"]]}
    for s in p["shops"]:
        events.publish("refiner.lot_confirmed", {**summary, "shop_id": s["id"]})
    return lot


def lot_view(session: Session, lot: RefinerLot) -> dict:
    """A confirmed lot as recorded: each allocation with its order, shop and entry, and the unattributed rest."""
    rows = session.execute(text("""
      SELECT a.id, a.order_id, a.fine_mg, a.unattributed, a.weight, a.cap_mg, a.unexplained_before_mg,
             o.code, o.process, o.design, o.shop_id, s.name AS shop_name, l.seq, l.hash
      FROM allocations a LEFT JOIN orders o ON o.id = a.order_id LEFT JOIN shops s ON s.id = a.shop_id
      LEFT JOIN ledger_entries l ON l.id = a.ledger_entry_id
      WHERE a.lot_id = :lot ORDER BY a.unattributed, a.fine_mg DESC"""), {"lot": lot.id}).mappings()
    orders, unattributed = [], 0
    for r in rows:
        if r["unattributed"]:
            unattributed += r["fine_mg"] or 0
            continue
        o = session.get(Order, r["order_id"])
        from app.domain import massbalance
        b = massbalance.order_balance(session, o.id)
        before = r["unexplained_before_mg"]
        orders.append({"order_id": str(r["order_id"]), "code": r["code"], "process": r["process"],
                       "design": r["design"], "shop_id": str(r["shop_id"]), "shop_name": r["shop_name"],
                       "share_mg": r["fine_mg"], "issued_mg": b["issued"], "observed_loss_mg": b["observed_loss"],
                       "unexplained_before_mg": before, "unexplained_after_mg": before - r["fine_mg"],
                       "wastage_ppt": b["wastage_ppt"], "unexplained_before_ppt": _ppt(before, b["issued"]),
                       "unexplained_after_ppt": _ppt(before - r["fine_mg"], b["issued"]),
                       "unexplained_now_ppt": b["unexplained_ppt"], "seq": r["seq"], "hash": r["hash"]})
    allocated = sum(o["share_mg"] for o in orders)
    return {"id": str(lot.id), "lot_no": lot.lot_no, "refiner_name": lot.refiner_name,
            "karigar_id": str(lot.karigar_id), "karigar_name": karigar_name(session, lot.karigar_id),
            "slip_date": lot.slip_date.isoformat() if lot.slip_date else None,
            "period_start": lot.period_start.isoformat() if lot.period_start else None,
            "period_end": lot.period_end.isoformat() if lot.period_end else None,
            "gross_mg": lot.dust_gross_mg, "fineness_ppt": lot.fineness_ppt, "recovered_mg": lot.recovered_fine_mg,
            "declared_off_platform_mg": lot.declared_off_platform_fine_mg or 0,
            "photo_id": str(lot.slip_photo_id) if lot.slip_photo_id else None,
            "orders": orders, "shops": sorted({o["shop_name"] for o in orders}),
            "allocated_mg": allocated, "unattributed_mg": unattributed,
            "sums_exact": allocated + unattributed == lot.recovered_fine_mg,
            "created_at": lot.created_at.isoformat() if lot.created_at else None, "synthetic": lot.synthetic}
