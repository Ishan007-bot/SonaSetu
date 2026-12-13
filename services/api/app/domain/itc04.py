"""ITC-04 export (build.md 5.7): goods sent to job workers (Table 4) and goods received back from
the same job worker, with losses and wastes (Table 5A), in the column order of the GSTN ITC-04
offline tool, so the jeweller or CA can paste the rows straight into the tool.

Header source: GSTN "Form GST ITC-04 Offline Utility" user manual (tutorial.gst.gov.in/downloads/
formgstitc04.pdf), screenshots of offline tool v2.10/v2.11. Copied character for character,
without the "*" that marks mandatory fields.
  - TABLE_5A: every column is visible in the v2.11 Table 5A screenshot.
  - TABLE_4: the first ten columns are visible in the v2.10/v2.11 Table 4 screenshots. The last
    four were cut off in the screenshot; their names come from the same manual's field table for
    Table 4. Check them against the tool you download (gst.gov.in > Downloads > Offline Tools)
    and edit TABLE_4_UNVERIFIED if they differ.
"""
from __future__ import annotations

import csv
import io
import uuid
import zipfile
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import gst
from app.domain import challan as ch
from app.models import Challan, Order

TABLE_4_VERIFIED = [
    "GSTIN of Job Worker (JW)", "State (in case of unregistered JW)", "Job Worker's Type",
    "Challan Number", "Challan Date (dd-mm-yyyy)", "Types of Goods", "Description of Goods",
    "Unique Quantity Code (UQC)", "Quantity", "Taxable Value (in Rupees)",
]
TABLE_4_UNVERIFIED = ["Supplier's Type", "Tax Rate%", "Cess", "Action"]
TABLE_4 = TABLE_4_VERIFIED + TABLE_4_UNVERIFIED

TABLE_5A = [
    "GSTIN of Job Worker(JW)", "State (in case of unregistered JW)",
    "Original Challan Number issued by Principal", "Original Challan Date issued by Principal (dd-mm-yyyy)",
    "Challan Number issued by Job worker", "Challan Date issued by worker (dd-mm-yyyy)",
    "Nature of Job Work done", "Description of Goods", "Unique Quantity Code (UQC)", "Quantity",
    "Unique Quantity Code (UQC)", "Quantity",          # the second pair sits under "Losses and wastes"
    "Action",
]

PERIODS = {  # ITC-04 tax periods (turnover above Rs 5 crore: half-yearly; up to Rs 5 crore: annual)
    "H1": ("Apr-Sep", 4, 9), "H2": ("Oct-Mar", 10, 3), "FY": ("Apr-Mar", 4, 3),
}


@dataclass
class Period:
    fy: str          # "26-27"
    code: str        # H1 | H2 | FY
    start: date
    end: date
    label: str       # "Apr-Sep 2026-27"
    due: date        # 25th of the month after the period


def period(fy: str, code: str) -> Period:
    if code not in PERIODS:
        raise ValueError("period must be H1, H2 or FY")
    fy_start, fy_end = ch.fy_bounds(fy)
    if code == "H1":
        start, end, due = fy_start, date(fy_start.year, 9, 30), date(fy_start.year, 10, 25)
    elif code == "H2":
        start, end, due = date(fy_start.year, 10, 1), fy_end, date(fy_end.year, 4, 25)
    else:
        start, end, due = fy_start, fy_end, date(fy_end.year, 4, 25)
    return Period(fy, code, start, end, f"{PERIODS[code][0]} 20{fy}", due)


def _q2(mg: int) -> str:
    """Grams with 2 decimals (the tool's limit), half-even: 19907 mg -> '19.91'."""
    return str((Decimal(mg) / 1000).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN))


def _d(iso: str | None) -> str:
    return date.fromisoformat(iso).strftime("%d-%m-%Y") if iso else ""


def _cut(s: str, n: int) -> str:
    # the tool allows letters, digits, space, "/" and "-" only
    clean = "".join(c if c.isalnum() or c in " /-" else " " for c in s)
    words, out = clean.split(), ""
    for w in words:                      # cut at a word boundary, never mid-word
        if len(out) + len(w) + (1 if out else 0) > n:
            break
        out = f"{out} {w}" if out else w
    return out or clean[:n]


def _worker_ids(j: dict) -> tuple[str, str]:
    """Either GSTIN or (for an unregistered job worker) the state, never both."""
    return (j["gstin"], "") if j.get("gstin") else ("", gst.state_label(j.get("state_code")))


def table4_rows(challans: list[Challan]) -> list[list[str]]:
    rows = []
    for c in challans:
        p = c.payload
        gstin, state = _worker_ids(p["job_worker"])
        for ln in p["lines"]:
            rows.append([
                gstin, state, "Non SEZ", p["number"], _d(p["date"]), "Inputs",
                _cut(ln["description"], gst.ITC04_DESC_MAX_TABLE4), gst.UQC_ITC04, _q2(ln["gross_mg"]),
                ch.rupees(ln["value_paise"]).replace(",", ""),
                "Non SEZ", f"{p['tax']['applicable_rate_ppt'] / 10:g}", "0", "Add",
            ])
    return rows


def table5a_rows(session: Session, challans: list[Challan]) -> list[list[str]]:
    """One row per line returned. Losses and wastes (gross grams) go on the finished-piece row:
    gross issued minus gross returned as piece and scrap, never below zero."""
    rows = []
    for c in challans:
        p = c.payload
        gstin, state = _worker_ids(p["job_worker"])
        orig = p.get("original_challan") or {}
        issued_gross = sum(x.payload["total_gross_mg"] for x in session.scalars(
            select(Challan).where(Challan.order_id == c.order_id, Challan.direction == "out")))
        returned_gross = sum(ln["gross_mg"] for ln in p["lines"])
        loss = max(0, issued_gross - returned_gross)
        for i, ln in enumerate(p["lines"]):
            rows.append([
                gstin, state, orig.get("number", ""), _d(orig.get("date")),
                "", "",                                   # the karigar's own challan, if he issues one
                _cut(p["order"]["process"], gst.ITC04_DESC_MAX_TABLE5),
                _cut(ln["description"], gst.ITC04_DESC_MAX_TABLE5), gst.UQC_ITC04, _q2(ln["gross_mg"]),
                gst.UQC_ITC04 if i == 0 and loss else "", _q2(loss) if i == 0 and loss else "",
                "Add",
            ])
    return rows


def challans_in(session: Session, shop_id: uuid.UUID, per: Period, direction: str) -> list[Challan]:
    return list(session.scalars(select(Challan).where(
        Challan.shop_id == shop_id, Challan.direction == direction,
        Challan.date >= per.start, Challan.date <= per.end).order_by(Challan.date, Challan.number)))


def build(session: Session, shop_id: uuid.UUID, per: Period) -> dict:
    out = challans_in(session, shop_id, per, "out")
    back = challans_in(session, shop_id, per, "back")
    t4, t5 = table4_rows(out), table5a_rows(session, back)
    # gold still with job workers at the end of the period (for the reminder text)
    open_orders = [c.payload["order"]["code"] for c in out
                   if session.get(Order, c.order_id).status in ("issued", "in_progress")]
    return {
        "period": {"fy": per.fy, "code": per.code, "label": per.label, "start": per.start.isoformat(),
                   "end": per.end.isoformat(), "due": per.due.isoformat()},
        "table4": {"headers": TABLE_4, "unverified_headers": TABLE_4_UNVERIFIED, "rows": t4},
        "table5a": {"headers": TABLE_5A, "rows": t5},
        "totals": {
            "sent_gross_mg": sum(c.payload["total_gross_mg"] for c in out),
            "back_gross_mg": sum(c.payload["total_gross_mg"] for c in back),
            "challans_out": len(out), "challans_back": len(back),
            "losses_gross_mg": sum(int(Decimal(r[11]) * 1000) for r in t5 if r[11]),
        },
        "still_with_job_workers": open_orders,
        "note": "Quantities are in grams with 2 decimals, the most the GSTN tool accepts; the ledger keeps milligrams.",
    }


def to_csv(headers: list[str], rows: list[list[str]]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(headers)
    w.writerows(rows)
    return ("﻿" + buf.getvalue()).encode("utf-8")     # BOM so Excel opens it as UTF-8


def to_zip(data: dict, shop_name: str) -> bytes:
    per = data["period"]
    stem = f"ITC-04_{per['code']}_{per['fy']}"
    readme = (f"ITC-04 rows for {shop_name}, {per['label']} ({per['start']} to {per['end']}). Due by {per['due']}.\n"
              "Open the GSTN ITC-04 offline tool, paste table4.csv into the 'Table 4' sheet and table5a.csv into\n"
              "'Table 5A', then Validate Sheet and Generate JSON. " + data["note"] + "\n"
              "Columns marked for checking in Table 4: " + ", ".join(data["table4"]["unverified_headers"]) + ".\n"
              "Generated by SonaSetu from sealed ledger entries. Have your CA review before filing.\n")
    mem = io.BytesIO()
    with zipfile.ZipFile(mem, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(f"{stem}_table4.csv", to_csv(data["table4"]["headers"], data["table4"]["rows"]))
        z.writestr(f"{stem}_table5a.csv", to_csv(data["table5a"]["headers"], data["table5a"]["rows"]))
        z.writestr("README.txt", readme)
    return mem.getvalue()

