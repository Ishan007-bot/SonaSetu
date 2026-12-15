"""The Order Agent's tools (build.md 7.2). One implementation, two doors:

- HTTP: /tools/* (app/routers/tools.py), for Lyzr's Custom OpenAPI tool once the API has a public URL;
- in process: app/agents/order_agent.py runs the same functions when the agent asks for them in its answer.

Every call is written to agent_steps and pushed to the Control Room. Tools only read or propose: there is no
tool to approve, pay, edit or delete (the approval gate is kept by absence). Numbers in messages are filled
in by code from the ledger; the agent chooses which message, never the figures in it.
"""
from __future__ import annotations

import re
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from statistics import median

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import events
from app.domain import challan as challans
from app.domain import massbalance
from app.models import (AgentRun, AgentStep, Challan, Followup, Handoff, Karigar, LedgerEntry, Message, Order, Proposal,
                        Shop, Terms, User)

OPEN = ("issued", "in_progress")
MAX_MESSAGES_PER_ORDER_PER_DAY = 5
SAME_TEMPLATE_GAP = timedelta(hours=12)
FOLLOWUP_GAP = timedelta(hours=12)
BANNED = ("chori", "chor", "theft", "thief", "steal", "चोरी", "चोर", "চুরি", "চোর", "ಕಳ್ಳತನ", "ಕಳ್ಳ")
LANGS = ("hi", "bn", "kn", "en")
AWAITS_CONFIRMATION = ("issue_notice", "confirm_reminder")


def confirmation_status(session: Session, entry_id: int) -> str | None:
    """The karigar's latest word on a ledger entry: confirmed, disputed, or None (not yet)."""
    from app.models import Confirmation
    return session.scalar(select(Confirmation.status).where(Confirmation.ledger_entry_id == entry_id,
                                                            Confirmation.party == "karigar")
                          .order_by(Confirmation.at.desc()).limit(1))


class ToolError(Exception):
    """A refusal the agent should read (bad args, rate limit). Returned as {"ok": false, "error": ...}."""


def _g(mg: int | None) -> str:
    return f"{(mg or 0) / 1000:.3f}"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _order(session: Session, code: str | None) -> Order:
    if not code:
        raise ToolError("order_code is required")
    o = session.scalar(select(Order).where(Order.code == str(code).strip().upper()))
    if o is None:
        raise ToolError(f"order {code} not found")
    return o


def _karigar(session: Session, karigar_id) -> tuple[Karigar | None, User | None]:
    if karigar_id is None:
        return None, None
    k = session.get(Karigar, uuid.UUID(str(karigar_id)))
    return k, (session.get(User, k.user_id) if k and k.user_id else None)


def karigar_language(k: Karigar | None, u: User | None) -> str:
    for lang in [*(k.languages or [] if k else []), u.language if u else None]:
        if lang in LANGS:
            return lang
    return "hi"


# ---------------------------------------------------------------- message templates (code fills the numbers)
TEMPLATES: dict[str, dict[str, str]] = {
    "issue_notice": {
        "hi": "{name} जी, {code} के लिए {grams} ग्राम सोना ({purity}) भेजा गया है। चालान {challan}। वज़न सही हो तो 'हाँ' बोलिए।",
        "bn": "{name} জি, {code}-এর জন্য {grams} গ্রাম সোনা ({purity}) পাঠানো হয়েছে। চালান {challan}। ওজন ঠিক থাকলে 'হ্যাঁ' বলুন।",
        "kn": "{name} ಜೀ, {code}ಗಾಗಿ {grams} ಗ್ರಾಂ ಚಿನ್ನ ({purity}) ಕಳಿಸಲಾಗಿದೆ. ಚಲನ್ {challan}. ತೂಕ ಸರಿ ಇದ್ದರೆ 'ಹೌದು' ಅನ್ನಿ.",
        "en": "{name} ji, {grams} g of gold ({purity}) has been sent for {code}. Challan {challan}. Please say 'yes' if the weight is right.",
    },
    "confirm_reminder": {
        "hi": "{name} जी, {code} का {grams} ग्राम सोना मिल गया? एक बार 'हाँ' बोल दीजिए।",
        "bn": "{name} জি, {code}-এর {grams} গ্রাম সোনা পেয়েছেন? একবার 'হ্যাঁ' বলে দিন।",
        "kn": "{name} ಜೀ, {code}ದ {grams} ಗ್ರಾಂ ಚಿನ್ನ ಸಿಕ್ಕಿತಾ? ಒಮ್ಮೆ 'ಹೌದು' ಅನ್ನಿ.",
        "en": "{name} ji, did you receive the {grams} g of gold for {code}? Please say 'yes' once.",
    },
    "due_reminder": {
        "hi": "{name} जी, {code} {due} तक चाहिए। काम कैसा चल रहा है?",
        "bn": "{name} জি, {code} {due}-এর মধ্যে লাগবে। কাজ কেমন চলছে?",
        "kn": "{name} ಜೀ, {code} {due}ರೊಳಗೆ ಬೇಕು. ಕೆಲಸ ಹೇಗೆ ನಡೀತಿದೆ?",
        "en": "{name} ji, {code} is needed by {due}. How is the work going?",
    },
    "return_noted": {
        "hi": "{name} जी, {code} की वापसी दर्ज हो गई: {piece} ग्राम गहना, {scrap} ग्राम बुरादा। धन्यवाद।",
        "bn": "{name} জি, {code}-এর ফেরত লেখা হয়েছে: {piece} গ্রাম গয়না, {scrap} গ্রাম গুঁড়ো। ধন্যবাদ।",
        "kn": "{name} ಜೀ, {code} ವಾಪಸು ದಾಖಲಾಗಿದೆ: {piece} ಗ್ರಾಂ ಆಭರಣ, {scrap} ಗ್ರಾಂ ಚೂರು. ಧನ್ಯವಾದ.",
        "en": "{name} ji, the return for {code} is recorded: {piece} g piece, {scrap} g scrap. Thank you.",
    },
    "jeweller_note": {
        "hi": "{code}: {note}", "bn": "{code}: {note}", "kn": "{code}: {note}", "en": "{code}: {note}",
    },
}
TEMPLATE_USES = {
    "issue_notice": "gold was just issued; tells the karigar the weight, purity and challan, asks for a yes",
    "confirm_reminder": "the karigar has not confirmed the issued weight",
    "due_reminder": "the due date is close; asks how the work is going",
    "return_noted": "a return was recorded; thanks the karigar with the piece and scrap weights",
    "jeweller_note": "a short note to the jeweller in your own words (no numbers; the order card has them)",
}


def _facts(session: Session, o: Order) -> dict:
    k, u = _karigar(session, o.karigar_id)
    issue = session.scalar(select(LedgerEntry).where(LedgerEntry.order_id == o.id, LedgerEntry.kind == "ISSUE")
                           .order_by(LedgerEntry.seq.desc()))
    ch = session.scalar(select(Challan).where(Challan.order_id == o.id, Challan.direction == "out")
                        .order_by(Challan.created_at.desc()))
    b = massbalance.order_balance(session, o.id)
    return {"name": (u.name if u and u.name else "Karigar").split()[0], "code": o.code,
            "grams": _g(issue.gross_mg) if issue else None,
            "purity": f"{issue.purity_ppt / 1000 * 24:.0f}K, {issue.purity_ppt}" if issue else None,
            "challan": ch.number if ch else "—", "due": o.due_date.strftime("%d %b") if o.due_date else "—",
            "piece": _g(sum(e.gross_mg for e in massbalance.order_entries(session, o.id) if e.kind == "RETURN_PIECE")),
            "scrap": _g(sum(e.gross_mg for e in massbalance.order_entries(session, o.id) if e.kind == "RETURN_SCRAP")),
            "fine_out": _g(b["issued"])}


def render(template: str, lang: str, facts: dict, note: str = "") -> str:
    if template not in TEMPLATES:
        raise ToolError(f"unknown template {template!r}; use one of {', '.join(TEMPLATES)}")
    tpl = TEMPLATES[template].get(lang) or TEMPLATES[template]["en"]
    need = set(re.findall(r"{(\w+)}", tpl)) - {"note"}
    missing = [n for n in need if facts.get(n) in (None, "")]
    if missing:
        raise ToolError(f"template {template} needs {', '.join(missing)}, which this order does not have yet")
    return tpl.format(**{**facts, "note": note})


def _check_note(note: str) -> str:
    note = " ".join((note or "").split())[:240]
    if not note:
        raise ToolError("jeweller_note needs a note")
    if re.search(r"\d", note):
        raise ToolError("notes may not contain numbers: the order card shows the figures from the ledger")
    if any(b in note.lower() for b in BANNED):
        raise ToolError("never blame anyone in a message")
    return note


# ---------------------------------------------------------------- the tools
def get_order(session: Session, run_id, args: dict) -> dict:
    o = _order(session, args.get("order_code"))
    k, u = _karigar(session, o.karigar_id)
    t = session.scalar(select(Terms).where(Terms.shop_id == o.shop_id, Terms.karigar_id == o.karigar_id,
                                           Terms.process == o.process))
    b = massbalance.order_balance(session, o.id)
    entries = massbalance.order_entries(session, o.id)
    today = date.today()
    return {
        "code": o.code, "status": o.status, "process": o.process, "design": o.design, "pieces": o.pieces,
        "due_date": o.due_date.isoformat() if o.due_date else None,
        "occasion_date": o.occasion_date.isoformat() if o.occasion_date else None,
        "days_to_due": (o.due_date - today).days if o.due_date else None,
        "karigar": {"id": str(k.id) if k else None, "name": u.name if u else None,
                    "language": karigar_language(k, u), "skills": k.skills if k else None},
        "terms": None if t is None else {
            "wastage_allowance_pct": (t.wastage_allowance_ppt or 0) / 10,
            "labour_per_g_rupees": (t.labour_rate_paise_per_g or 0) / 100 or None,
            "labour_per_piece_rupees": (t.labour_rate_paise_per_piece or 0) / 100 or None,
            "sweepings_owner": t.sweepings_owner},
        "balance_fine_g": {k2: (_g(v) if k2.endswith("ppt") is False else v) for k2, v in b.items()},
        "timeline": [{"seq": e.seq, "kind": e.kind, "gross_g": _g(e.gross_mg), "purity_ppt": e.purity_ppt,
                      "hash": e.hash[:10], "karigar_confirmation": confirmation_status(session, e.id)}
                     for e in entries],
        "challans": [{"number": c.number, "direction": c.direction}
                     for c in session.scalars(select(Challan).where(Challan.order_id == o.id))],
        "messages_sent": session.scalar(select(func.count()).select_from(Message)
                                        .where(Message.order_id == o.id)) or 0,
    }


def get_karigar_load(session: Session, run_id, args: dict) -> dict:
    k, u = _karigar(session, args.get("karigar_id"))
    if k is None:
        raise ToolError("karigar not found")
    orders = list(session.scalars(select(Order).where(Order.karigar_id == k.id)))
    open_orders = [o for o in orders if o.status in OPEN]
    in_hand = 0
    for o in open_orders:
        b = massbalance.order_balance(session, o.id)
        in_hand += b["issued"] - b["piece"] - b["scrap"]
    days: dict[str, list[int]] = {}
    for o in orders:
        es = massbalance.order_entries(session, o.id)
        out = next((e for e in es if e.kind == "ISSUE"), None)
        back = next((e for e in es if e.kind == "RETURN_PIECE"), None)
        if out and back and out.created_at and back.created_at:
            days.setdefault(o.process or "other", []).append(max(0, (back.created_at - out.created_at).days))
    return {"karigar_id": str(k.id), "name": u.name if u else None, "skills": k.skills,
            "open_orders": [{"code": o.code, "status": o.status,
                             "due_date": o.due_date.isoformat() if o.due_date else None} for o in open_orders],
            "gold_in_hand_fine_g": _g(in_hand),
            "typical_days": {p: median(v) for p, v in days.items()}}


def get_terms(session: Session, run_id, args: dict) -> dict:
    q = select(Terms)
    for key, col in (("shop_id", Terms.shop_id), ("karigar_id", Terms.karigar_id)):
        if args.get(key):
            q = q.where(col == uuid.UUID(str(args[key])))
    if args.get("process"):
        q = q.where(Terms.process == args["process"])
    rows = list(session.scalars(q.limit(10)))
    return {"terms": [{"karigar_id": str(t.karigar_id), "process": t.process,
                       "wastage_allowance_pct": (t.wastage_allowance_ppt or 0) / 10,
                       "sweepings_owner": t.sweepings_owner} for t in rows]}


def get_ledger(session: Session, run_id, args: dict) -> dict:
    o = _order(session, args.get("order_code"))
    return {"order_code": o.code, "entries": [
        {"seq": e.seq, "kind": e.kind, "gross_g": _g(e.gross_mg), "fine_g": _g(e.fine_mg),
         "purity_ppt": e.purity_ppt, "hash": e.hash[:16], "prev": e.prev_hash[:16]}
        for e in massbalance.order_entries(session, o.id)]}


def request_challan(session: Session, run_id, args: dict) -> dict:
    o = _order(session, args.get("order_code"))
    kind = (args.get("kind") or "ISSUE").upper()
    if kind not in ("ISSUE", "RETURN_PIECE"):
        raise ToolError("kind must be ISSUE or RETURN_PIECE")
    entry = session.scalar(select(LedgerEntry).where(LedgerEntry.order_id == o.id, LedgerEntry.kind == kind)
                           .order_by(LedgerEntry.seq.desc()))
    if entry is None:
        raise ToolError(f"{o.code} has no {kind} entry yet")
    existed = session.scalar(select(Challan).where(Challan.ledger_entry_id == entry.id)) is not None
    c = challans.create_for_entry(session, entry)
    missing = (c.payload or {}).get("missing", [])
    out = {"order_code": o.code, "number": c.number, "date": c.date.isoformat(), "direction": c.direction,
           "already_existed": existed, "missing_fields": missing,
           "pdf": f"/api/challans/{c.id}/pdf", "challan_id": str(c.id)}
    from app.agents import compliance_agent
    done = compliance_agent.latest(session, c.shop_id).get(c.number)
    if done is None:
        # the Order Agent hands the challan to the Compliance Agent (build.md 5.6 and 7.1: a managed agent), once per
        # challan. Its run commits, so it goes in its own session; it reads only committed ledger rows and this payload.
        with Session(bind=session.get_bind(), expire_on_commit=False) as own:
            done = compliance_agent.run(own, c, trigger=f"handoff.{kind}")
    out["compliance"] = {k: done[k] for k in ("ok", "issues", "reminders", "mode", "run_id")}
    return out


def send_message(session: Session, run_id, args: dict) -> dict:
    o = _order(session, args.get("order_code"))
    to = (args.get("to") or "karigar").lower()
    if to not in ("karigar", "jeweller"):
        raise ToolError("to must be karigar or jeweller")
    template = args.get("template") or ""
    k, u = _karigar(session, o.karigar_id)
    lang = karigar_language(k, u) if to == "karigar" else "en"
    note = _check_note(args.get("note", "")) if template == "jeweller_note" else ""
    if (template == "jeweller_note") != (to == "jeweller"):
        raise ToolError("jeweller_note goes to the jeweller; the other templates go to the karigar")
    text = render(template, lang, _facts(session, o), note)
    now = _now()
    recent = list(session.scalars(select(Message).where(Message.order_id == o.id, Message.direction == "out",
                                                       Message.created_at >= now - timedelta(days=1))))
    if len(recent) >= MAX_MESSAGES_PER_ORDER_PER_DAY:
        raise ToolError(f"rate limit: {MAX_MESSAGES_PER_ORDER_PER_DAY} messages per order per day")
    if template != "jeweller_note" and any(m.template == template and m.to_party == to and m.created_at
                                           and m.created_at >= now - SAME_TEMPLATE_GAP for m in recent):
        raise ToolError(f"{template} was already sent to the {to} in the last 12 hours")
    meta = None
    if template in AWAITS_CONFIRMATION:          # the karigar's next "haan" confirms this entry (M8)
        issue = session.scalar(select(LedgerEntry).where(LedgerEntry.order_id == o.id, LedgerEntry.kind == "ISSUE")
                               .order_by(LedgerEntry.seq.desc()))
        if issue is not None:
            meta = {"await": "confirm_entry", "entry_id": issue.id, "order_code": o.code,
                    "grams": _g(issue.gross_mg), "kind": "ISSUE"}
    m = Message(id=uuid.uuid4(), shop_id=o.shop_id, order_id=o.id, karigar_id=o.karigar_id,
                run_id=_uuid(run_id), to_party=to, language=lang, template=template, text=text,
                voice=to == "karigar", status="queued", created_at=now, direction="out", meta=meta)
    session.add(m)
    session.flush()
    events.publish_after_commit(session, "message.queued", {
        "id": str(m.id), "shop_id": str(o.shop_id), "order_code": o.code, "to": to, "language": lang,
        "template": template, "text": text, "voice": m.voice, "run_id": str(run_id) if run_id else None,
        "karigar_id": str(o.karigar_id) if o.karigar_id else None, "direction": "out"})
    return {"message_id": str(m.id), "to": to, "language": lang, "text": text, "voice": m.voice,
            "status": "queued", "channel": "sim"}


def schedule_followup(session: Session, run_id, args: dict) -> dict:
    o = _order(session, args.get("order_code"))
    hours = args.get("in_hours")
    try:
        hours = float(hours)
    except (TypeError, ValueError):
        raise ToolError("in_hours must be a number of hours") from None
    if not 1 <= hours <= 24 * 30:
        raise ToolError("in_hours must be between 1 and 720")
    due = _now() + timedelta(hours=hours)
    clash = session.scalar(select(Followup).where(Followup.order_id == o.id, Followup.done.is_(False),
                                                  Followup.due_at > due - FOLLOWUP_GAP,
                                                  Followup.due_at < due + FOLLOWUP_GAP))
    if clash is not None:
        raise ToolError(f"a follow-up for {o.code} is already due at {clash.due_at.isoformat(timespec='minutes')}"
                        " (at most one per 12 hours)")
    f = Followup(id=uuid.uuid4(), order_id=o.id, due_at=due, purpose=(args.get("purpose") or "check")[:80],
                 done=False, run_id=_uuid(run_id))
    session.add(f)
    session.flush()
    return {"followup_id": str(f.id), "order_code": o.code, "due_at": due.isoformat(timespec="minutes"),
            "purpose": f.purpose}


def propose_reassignment(session: Session, run_id, args: dict) -> dict:
    o = _order(session, args.get("order_code"))
    k, u = _karigar(session, args.get("to_karigar_id"))
    if k is None:
        raise ToolError("to_karigar_id not found")
    if k.id == o.karigar_id:
        raise ToolError("that karigar already has this order")
    p = Proposal(id=uuid.uuid4(), shop_id=o.shop_id, order_id=o.id, run_id=_uuid(run_id), kind="reassign",
                 payload={"to_karigar_id": str(k.id), "to_name": u.name if u else None},
                 reason=(args.get("reason") or "")[:400], status="pending")
    session.add(p)
    session.flush()
    return {"proposal_id": str(p.id), "status": "pending", "needs": "the jeweller accepts or declines"}


def handoff_to_cafe(session: Session, run_id, args: dict) -> dict:
    o = _order(session, args.get("order_code"))
    h = Handoff(id=uuid.uuid4(), shop_id=o.shop_id, order_id=o.id, run_id=_uuid(run_id),
                reason=(args.get("reason") or "")[:400], status="open")
    session.add(h)
    session.flush()
    return {"handoff_id": str(h.id), "status": "open"}


def compute_settlement(session: Session, run_id, args: dict) -> dict:
    """Code computes the lines (build.md 5.8); nothing is stored."""
    from app.domain import settlement as st
    o = _order(session, args.get("order_code"))
    try:
        c = st.compute(session, o)
    except st.Blocked as e:
        raise ToolError(str(e)) from e
    return {"order_code": o.code, "lines": c["lines"], "total_paise": c["total_paise"], "terms": c["terms"]}


def propose_settlement(session: Session, run_id, args: dict) -> dict:
    """Store the draft with the Settlement Agent's reasons, status pending_approval, and ask the karigar. Approving
    and paying are for people only: there is no tool for either."""
    from app.domain import settlement as st
    o = _order(session, args.get("order_code"))
    # propose commits (the draft, the Settlement Agent's run, the karigar's question), so it runs in its own session
    # rather than inside this tool call's savepoint
    with Session(bind=session.get_bind(), expire_on_commit=False) as own:
        try:
            s = st.propose(own, own.get(Order, o.id), drafted_by="order_agent", run_id=_uuid(run_id))
        except st.Blocked as e:
            raise ToolError(str(e)) from e
        return {"settlement_id": str(s.id), "status": s.status, "total_paise": s.total_paise,
                "needs": "the jeweller approves in the app and the karigar says haan"}


@dataclass(frozen=True)
class Tool:
    fn: Callable[[Session, object, dict], dict]
    summary: str
    args: dict[str, str]
    writes: bool = False


TOOLS: dict[str, Tool] = {
    "get_order": Tool(get_order, "order, karigar, terms, fine-gold balance, timeline, challans",
                      {"order_code": "e.g. A-1042"}),
    "get_karigar_load": Tool(get_karigar_load, "open orders, gold in hand, typical days per process",
                             {"karigar_id": "uuid"}),
    "get_terms": Tool(get_terms, "agreed terms", {"shop_id": "uuid?", "karigar_id": "uuid?", "process": "str?"}),
    "get_ledger": Tool(get_ledger, "ledger entries of an order with hashes", {"order_code": "str"}),
    "send_message": Tool(send_message, "queue a voice/text message; code fills every number",
                         {"order_code": "str", "to": "karigar|jeweller",
                          "template": "|".join(TEMPLATES), "note": "only for jeweller_note; no numbers"}, True),
    "schedule_followup": Tool(schedule_followup, "a check later (max 1 per order per 12 h)",
                              {"order_code": "str", "in_hours": "number", "purpose": "str"}, True),
    "propose_reassignment": Tool(propose_reassignment, "a proposal the jeweller accepts or declines",
                                 {"order_code": "str", "to_karigar_id": "uuid", "reason": "str"}, True),
    "request_challan": Tool(request_challan, "the Rule 55 challan for the latest movement (code fills it); the Compliance Agent checks it",
                            {"order_code": "str", "kind": "ISSUE|RETURN_PIECE"}, True),
    "compute_settlement": Tool(compute_settlement, "settlement lines computed by code (labour, GST, wastage)",
                               {"order_code": "str"}),
    "propose_settlement": Tool(propose_settlement, "store the settlement for both parties to approve",
                               {"order_code": "str"}, True),
    "handoff_to_cafe": Tool(handoff_to_cafe, "open a ticket for the JanAI Cafe operator",
                            {"order_code": "str", "reason": "str"}, True),
}


def catalogue() -> list[dict]:
    """What the agent is told about its tools (compact, so the prompt stays small)."""
    return [{"tool": n, "does": t.summary, "args": t.args} for n, t in TOOLS.items()]


def _uuid(v) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(v)) if v else None
    except ValueError:
        return None


def call(session: Session, run_id, name: str, args: dict | None, *, mode: str = "live",
         shop_id: uuid.UUID | None = None) -> dict:
    """Run one tool, log it as an agent step, push it to the Control Room. Never raises for agent mistakes."""
    args = dict(args or {})
    args.pop("run_id", None)
    tool = TOOLS.get(name)
    savepoint = session.begin_nested()
    try:
        if tool is None:
            raise ToolError(f"unknown tool {name!r}")
        result = {"ok": True, **tool.fn(session, run_id, args)}
        savepoint.commit()
    except ToolError as e:
        savepoint.rollback()
        result = {"ok": False, "error": str(e)}
    except Exception as e:  # noqa: BLE001  (a bad uuid, a missing row: the agent reads the error and moves on)
        savepoint.rollback()
        result = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:160]}"}
    rid = _uuid(run_id)
    if rid is not None and session.get(AgentRun, rid) is None:
        rid = None                      # a run id we never issued: the call still shows, but is not stored
    step = AgentStep(run_id=rid, tool=name, args=args, result=result, mode=mode, ok=result["ok"], at=_now())
    if rid is not None:
        session.add(step)
        session.flush()
    if shop_id is None and args.get("order_code"):
        shop_id = session.scalar(select(Order.shop_id).where(Order.code == str(args["order_code"]).upper()))
    events.publish_after_commit(session, "agent.step", {
        "run_id": str(rid) if rid else None, "shop_id": str(shop_id) if shop_id else None, "step_id": step.id,
        "tool": name, "args": args, "result": result, "mode": mode, "ok": result["ok"],
        "at": step.at.isoformat()})
    session.commit()
    return result


def shop_exists(session: Session, shop_id) -> bool:
    return session.get(Shop, shop_id) is not None
