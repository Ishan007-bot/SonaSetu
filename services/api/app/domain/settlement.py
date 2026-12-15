"""Settlement (build.md 5.8; M11): code computes the lines, two people approve, then a simulated UPI payment.

    returned -> draft (lines by code, reasons by the Settlement Agent) -> pending_approval
    jeweller approves in the app  +  karigar says "haan" to the spoken summary (read back to them)  -> approved
    pay -> paid, with a SIMUPI-xxxxxxxxxx reference, labelled simulated

Either party saying no -> rejected (a new draft can be made). Paying needs both approvals on record: `pay` checks the
approvals table itself, not just the status. Excess loss beyond the allowance is a line for discussion, never a
deduction. No agent tool can approve or pay (build.md 7.3: the gate is enforced by absence).
"""
from __future__ import annotations

import re
import secrets
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import events
from app.domain import massbalance
from app.models import Approval, Karigar, Order, Settlement, Shop, Terms, User

PARTIES = ("jeweller", "karigar")
SETTLEABLE = ("returned", "reconciled")


class Blocked(Exception):
    """The action is not allowed in this state (the message says why)."""


def draft(order, terms, bal):
    """build.md 5.8, as written."""
    lines = []
    labour = (terms.labour_rate_paise_per_g * bal["piece"] // 1000
              if terms.labour_rate_paise_per_g else terms.labour_rate_paise_per_piece * order.pieces)
    lines.append({"code": "LABOUR", "paise": labour})
    lines.append({"code": "GST_5PCT_ON_JOBWORK", "paise": round(labour * 5 / 100)})
    allowance_mg = bal["issued"] * terms.wastage_allowance_ppt // 1000
    excess_mg = max(0, bal["unexplained"] - allowance_mg)
    lines.append({"code": "WASTAGE_WITHIN_ALLOWANCE_MG", "mg": min(bal["unexplained"], allowance_mg)})
    if excess_mg:
        lines.append({"code": "EXCESS_LOSS_FOR_DISCUSSION_MG", "mg": excess_mg})  # never auto-deducted
    return lines


def total_paise(lines: list[dict]) -> int:
    """Money lines only (labour + GST); gold lines are grams for the record, never money."""
    return sum(l.get("paise", 0) for l in lines)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def terms_for(session: Session, order: Order) -> Terms:
    t = session.scalar(select(Terms).where(Terms.shop_id == order.shop_id, Terms.karigar_id == order.karigar_id,
                                           Terms.process == order.process))
    if t is None or not (t.labour_rate_paise_per_g or t.labour_rate_paise_per_piece):
        raise Blocked(f"no agreed labour rate for {order.code}'s karigar and process; agree terms first")
    return t


def compute(session: Session, order: Order) -> dict:
    if order.status not in SETTLEABLE:
        raise Blocked(f"{order.code} is {order.status}: a settlement is drafted once the piece is back")
    t = terms_for(session, order)
    b = massbalance.order_balance(session, order.id)
    lines = draft(order, t, {**b, "unexplained": max(b["unexplained"], 0)})
    return {"lines": lines, "total_paise": total_paise(lines), "balance": b,
            "terms": {"labour_rate_paise_per_g": t.labour_rate_paise_per_g,
                      "labour_rate_paise_per_piece": t.labour_rate_paise_per_piece,
                      "wastage_allowance_ppt": t.wastage_allowance_ppt or 0, "sweepings_owner": t.sweepings_owner}}


def current(session: Session, order: Order) -> Settlement | None:
    return session.scalar(select(Settlement).where(Settlement.order_id == order.id, Settlement.status != "rejected")
                          .order_by(Settlement.created_at.desc()).limit(1))


def karigar_of(session: Session, order: Order) -> tuple[Karigar, User | None]:
    k = session.get(Karigar, order.karigar_id)
    return k, (session.get(User, k.user_id) if k and k.user_id else None)


def propose(session: Session, order: Order, *, drafted_by: str, run_id=None) -> Settlement:
    """Draft and put up for approval; an open settlement for the order is returned as it is."""
    from app.agents import settlement_agent, tools
    from app.channels import karigar as channel

    s = current(session, order)
    if s is not None:
        return s
    c = compute(session, order)
    k, u = karigar_of(session, order)
    lang = tools.karigar_language(k, u)
    lang = lang if lang in settlement_agent.LANGS else "en"
    words = settlement_agent.reasons(session, order, c, lang)
    by = {r["code"]: r for r in words["reasons"]}
    lines = [{**l, "reason_jeweller": by[l["code"]]["jeweller"], "reason_karigar": by[l["code"]]["karigar"]}
             for l in c["lines"]]
    s = Settlement(id=uuid.uuid4(), order_id=order.id, shop_id=order.shop_id, lines=lines, total_paise=c["total_paise"],
                   status="pending_approval", drafted_by=drafted_by, reasons=words["reasons"],
                   karigar_summary=words["summary_karigar_voice"], run_id=uuid.UUID(words["run_id"]),
                   created_at=_now())
    session.add(s)
    order.status = "reconciled"
    session.flush()
    channel.ask_settlement(session, settlement=s, order=order, lang=lang, run_id=s.run_id)
    events.publish_after_commit(session, "settlement.proposed", {
        "settlement_id": str(s.id), "order_code": order.code, "shop_id": str(order.shop_id),
        "total_paise": s.total_paise, "drafted_by": drafted_by, "mode": words["mode"]})
    session.commit()
    return s


def approvals(session: Session, s: Settlement) -> dict[str, Approval]:
    rows = session.scalars(select(Approval).where(Approval.subject_type == "settlement", Approval.subject_id == s.id))
    return {a.party: a for a in rows}


def decide(session: Session, s: Settlement, *, party: str, decision: str, channel: str, evidence: dict | None = None) -> Settlement:
    """One decision per party. Approve twice is a no-op; changing a decision is not allowed."""
    if party not in PARTIES or decision not in ("approve", "reject"):
        raise ValueError("party must be jeweller or karigar; decision approve or reject")
    have = approvals(session, s)
    if party in have:
        if have[party].decision == decision:
            return s
        raise Blocked(f"the {party} already chose to {have[party].decision}")
    if s.status != "pending_approval":
        raise Blocked(f"this settlement is {s.status}")
    session.add(Approval(id=uuid.uuid4(), subject_type="settlement", subject_id=s.id, party=party, decision=decision,
                         channel=channel, evidence=evidence or {}, at=_now()))
    session.flush()
    have = approvals(session, s)
    if decision == "reject":
        s.status = "rejected"
    elif all(p in have and have[p].decision == "approve" for p in PARTIES):
        s.status = "approved"
    order = session.get(Order, s.order_id)
    events.publish_after_commit(session, "settlement.decided", {
        "settlement_id": str(s.id), "order_code": order.code, "shop_id": str(s.shop_id), "party": party,
        "decision": decision, "channel": channel, "status": s.status})
    session.commit()
    return s


_VPA = re.compile(r"^[A-Za-z0-9._-]{2,64}@[A-Za-z][A-Za-z0-9]{1,31}$")
_UTR = re.compile(r"^[A-Za-z0-9]{12,22}$")


def valid_vpa(v: str | None) -> bool:
    return bool(v and _VPA.match(v))


def upi_link(s: Settlement, vpa: str, name: str | None, code: str) -> str:
    """A standard UPI intent link (NPCI): any UPI app opens it with the payee and amount filled in."""
    from urllib.parse import quote
    return (f"upi://pay?pa={quote(vpa)}&pn={quote(name or 'Karigar')}&am={s.total_paise / 100:.2f}&cu=INR"
            f"&tn={quote('SonaSetu ' + code)}")


def pay(session: Session, s: Settlement, utr: str | None = None) -> Settlement:
    """Refused unless both parties approved (checked on the approvals themselves). Without a UTR it is the demo's
    simulated reference; with the bank's UTR (the jeweller paid through a real UPI app) that UTR is the reference."""
    if utr is not None and not _UTR.match(utr.strip()):
        raise Blocked("the UTR is 12 to 22 letters or digits, as in the bank's payment message")
    if s.status == "paid":
        return s
    have = approvals(session, s)
    missing = [p for p in PARTIES if p not in have or have[p].decision != "approve"]
    if missing or s.status != "approved":
        raise Blocked("cannot pay: waiting for the " + " and the ".join(missing or ["approval"]) + " to approve")
    from app.channels import karigar as channel
    s.upi_ref = utr.strip().upper() if utr else "SIMUPI-" + secrets.token_hex(5).upper()
    s.status, s.paid_at = "paid", _now()
    order = session.get(Order, s.order_id)
    order.status = "settled"
    session.flush()
    channel.tell_paid(session, settlement=s, order=order)
    events.publish_after_commit(session, "settlement.paid", {
        "settlement_id": str(s.id), "order_code": order.code, "shop_id": str(s.shop_id), "upi_ref": s.upi_ref,
        "total_paise": s.total_paise, "simulated": s.upi_ref.startswith("SIMUPI-")})
    session.commit()
    return s


def view(session: Session, s: Settlement) -> dict:
    order = session.get(Order, s.order_id)
    k, u = karigar_of(session, order)
    shop = session.get(Shop, s.shop_id) if s.shop_id else None
    have = approvals(session, s)
    lines = s.lines or []
    money = {l["code"]: l.get("paise") for l in lines if "paise" in l}
    return {
        "id": str(s.id), "order_code": order.code, "order_status": order.status, "process": order.process,
        "design": order.design, "shop_id": str(s.shop_id) if s.shop_id else None, "shop_name": shop.name if shop else None,
        "karigar": {"id": str(k.id), "name": u.name if u else None}, "status": s.status, "lines": lines,
        "labour_paise": money.get("LABOUR", 0), "gst_paise": money.get("GST_5PCT_ON_JOBWORK", 0),
        "total_paise": s.total_paise, "karigar_summary": s.karigar_summary, "drafted_by": s.drafted_by,
        "run_id": str(s.run_id) if s.run_id else None,
        "approvals": {p: ({"decision": a.decision, "channel": a.channel, "at": a.at.isoformat() if a.at else None,
                           "transcript": (a.evidence or {}).get("transcript")} if (a := have.get(p)) else None)
                      for p in PARTIES},
        "can_pay": s.status == "approved", "upi_ref": s.upi_ref,
        "simulated": s.upi_ref is None or s.upi_ref.startswith("SIMUPI-"),
        "pay_to": ({"upi_id": k.upi_id, "link": upi_link(s, k.upi_id, u.name if u else None, order.code)}
                   if valid_vpa(k.upi_id) else None),
        "paid_at": s.paid_at.isoformat() if s.paid_at else None,
        "created_at": s.created_at.isoformat() if s.created_at else None,
    }
