"""Compliance Agent (build.md 5.6, 5.7, 7.4): checks the GST job-work paperwork for one gold movement.

Code finds every problem (missing Rule 55 fields, a return not linked to its original challan, gold out for close to
a year) and every reminder (the 1-year return limit, the ITC-04 due date) and states each as a fact with the rule id
from the knowledge base (data/kb/gst_jobwork.md). The agent words them for the jeweller and cites the rule. It never
fills a value: a guard rejects an answer that drops or invents an issue, cites a rule we did not give, writes a
GSTIN, or uses a number that is not in the facts. On a rejected answer or no Lyzr, the same facts are said by template.
"""
from __future__ import annotations

import re
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import events
from app.agents import lyzr_client
from app.agents.contracts import ComplianceCheck
from app.domain import challan as ch
from app.domain import itc04
from app.models import AgentRun, AgentStep, Challan, LedgerEntry

KB_PATH = Path(__file__).resolve().parents[2] / "data" / "kb" / "gst_jobwork.md"   # /srv/data in the container
RULES = {
    "S143": "Section 143, CGST Act",
    "R45": "Rule 45, CGST Rules",
    "R55": "Rule 55, CGST Rules",
    "ITC04": "Form GST ITC-04, Rule 45(3)",
}
RETURN_DAYS = 365          # S143: inputs back within one year
WARN_DAYS = 300            # remind from here on
_GSTIN = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][0-9A-Z]Z[0-9A-Z]\b")
_NUM = re.compile(r"\d+(?:\.\d+)?")


def _kb_sections() -> dict[str, str]:
    """The knowledge base split by rule id, so each answer carries only the rules it cites."""
    try:
        text = KB_PATH.read_text(encoding="utf-8")
    except OSError:
        return {}
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r"## (\w+) · ", line)
        if m:
            cur = m.group(1)
            out[cur] = line[3:]
        elif cur:
            out[cur] += "\n" + line
    return {k: v.strip() for k, v in out.items()}


def _field_issue(missing: str) -> dict:
    field = missing.split(" (")[0]
    why = missing[len(field):].strip(" ()") or "missing"
    return {"field": field, "problem": why, "rule": "R55"}


def facts(session: Session, c: Challan, today: date | None = None) -> dict:
    today = today or date.today()
    p = c.payload
    issues = [_field_issue(m) for m in ch.missing_fields(p)]
    reminders: list[dict] = []
    if c.direction == "back" and not p.get("original_challan"):
        issues.append({"field": "original challan", "problem": "return not linked to the challan the gold went out on",
                       "rule": "R45"})
    if c.direction == "out":
        back = session.scalar(select(LedgerEntry.id).where(LedgerEntry.order_id == c.order_id,
                                                           LedgerEntry.kind == "RETURN_PIECE").limit(1))
        days = (today - c.date).days
        if back is None:
            limit = c.date + timedelta(days=RETURN_DAYS)
            if days >= RETURN_DAYS:
                issues.append({"field": "return within one year", "problem": f"gold out {days} days, past {limit.isoformat()}",
                               "rule": "S143"})
            reminders.append({"code": "RETURN_BY", "rule": "S143", "date": limit.isoformat(), "days_out": str(days),
                              "text": f"Gold on {c.number} must come back by {limit.isoformat()} "
                                      f"(one year from {c.date.isoformat()}); it has been out {days} days."
                              if days >= WARN_DAYS else
                              f"Gold on {c.number} must come back by {limit.isoformat()} (one year from {c.date.isoformat()})."})
    fy = p["financial_year"]
    half = itc04.period(fy, "H1" if c.date.month in range(4, 10) else "H2")
    year = itc04.period(fy, "FY")
    reminders.append({"code": "ITC04_DUE", "rule": "ITC04", "date": year.due.isoformat(), "half_year_date": half.due.isoformat(),
                      "text": (f"Report {c.number} in ITC-04 by {year.due.isoformat()}: the annual return ({year.label}) "
                               f"if turnover is up to ₹5 crore, or the half-yearly return ({half.label}) if above."
                               if half.due == year.due else
                               f"Report {c.number} in ITC-04: by {half.due.isoformat()} in the half-yearly return "
                               f"({half.label}) if turnover is above ₹5 crore, or by {year.due.isoformat()} in the "
                               f"annual return ({year.label}) if up to ₹5 crore.")})
    kb = _kb_sections()
    cited = sorted({i["rule"] for i in issues} | {r["rule"] for r in reminders})
    return {
        "challan": {"id": str(c.id), "number": c.number, "date": c.date.isoformat(), "direction": c.direction,
                    "financial_year": fy, "inter_state": p.get("inter_state"),
                    "job_worker_registered": bool(p["job_worker"].get("gstin"))},
        "order_code": p["order"]["code"], "today": today.isoformat(),
        "issues": issues, "reminders": reminders,
        "rules": {k: {"cite": RULES[k], "text": kb.get(k, RULES[k])} for k in cited},
    }


def fallback(f: dict) -> dict:
    cite = lambda k: f"{RULES[k]} ({k})"  # noqa: E731
    return {"ok": not f["issues"],
            "issues": [{"field": i["field"], "problem": i["problem"], "rule": cite(i["rule"])} for i in f["issues"]],
            "reminders": [f"{r['text']} [{cite(r['rule'])}]" for r in f["reminders"]]}


def _allowed_numbers(f: dict) -> set[str]:
    blob = " ".join([str(f["challan"]), str(f["issues"]), str(f["reminders"]), f["today"],
                     " ".join(v["cite"] + " " + v["text"] for v in f["rules"].values())])
    return set(_NUM.findall(blob))


def check(answer: dict, f: dict) -> list[str]:
    problems = []
    want = sorted(i["field"].lower() for i in f["issues"])
    got = sorted((i.get("field") or "").lower() for i in answer.get("issues", []))
    if got != want:
        problems.append(f"issues {got} != {want}")
    if bool(answer.get("ok")) != (not f["issues"]):
        problems.append("ok must be true only when there is no issue")
    for i in answer.get("issues", []):
        if not any(k in i.get("rule", "") or RULES[k] in i.get("rule", "") for k in f["rules"]):
            problems.append(f"rule {i.get('rule')!r} was not given")
    if len(answer.get("reminders", [])) < len(f["reminders"]):
        problems.append("a reminder was dropped")
    text = " ".join([str(answer.get("issues", "")), " ".join(answer.get("reminders", []))])
    if _GSTIN.search(text):
        problems.append("wrote a GSTIN: the agent never fills values")
    allowed = _allowed_numbers(f)
    for n in _NUM.findall(text.replace(f["challan"]["number"], "")):
        if n not in allowed:
            problems.append(f"number {n} was not given")
            break
    return problems


def run(session: Session, c: Challan, *, trigger: str = "challan.created", today: date | None = None) -> dict:
    """Check one challan; logs an agent run (shown in the Control Room) and returns the result."""
    f = facts(session, c, today)
    t0 = time.perf_counter()
    run_ = AgentRun(id=uuid.uuid4(), agent="compliance", trigger=trigger, order_id=c.order_id, shop_id=c.shop_id,
                    input=f, status="running", started_at=datetime.now(timezone.utc))
    session.add(run_)
    session.commit()
    events.publish("agent.run", {"run_id": str(run_.id), "agent": "compliance", "trigger": trigger, "status": "running",
                                 "order_code": f["order_code"], "shop_id": str(c.shop_id)})
    res = lyzr_client.chat("compliance", f, session_id=f"compliance-{run_.id}", user_id=f"sonasetu:{c.shop_id}",
                           contract=ComplianceCheck, fallback=lambda _m: fallback(f),
                           replay_input={k: v for k, v in f.items() if k not in ("today",)})
    data, mode = res.data, res.mode
    problems = check(data, f) if mode != "fallback" else []
    if problems:
        data, mode = fallback(f), "fallback"
    run_.output, run_.mode = {**data, "guard": problems, "error": res.error, "challan_number": c.number}, mode
    run_.ok, run_.status = True, "done"
    run_.latency_ms = int((time.perf_counter() - t0) * 1000)
    session.add(AgentStep(run_id=run_.id, tool="get_challan", args={"number": c.number},
                          result={"issues": f["issues"], "reminders": [r["code"] for r in f["reminders"]]}))
    session.add(AgentStep(run_id=run_.id, tool=f"{'lyzr' if res.mode == 'live' else res.mode}.compliance",
                          args={"rules": sorted(f["rules"])}, result={"error": res.error, "ms": res.latency_ms}))
    if problems:
        session.add(AgentStep(run_id=run_.id, tool="guard", args={}, result={"rejected": problems}))
    session.commit()
    summary = "paperwork complete" if data["ok"] else f"{len(data['issues'])} to fix on {c.number}"
    events.publish("agent.run", {"run_id": str(run_.id), "agent": "compliance", "mode": mode, "status": "done",
                                 "order_code": f["order_code"], "shop_id": str(c.shop_id), "ok": True, "trigger": trigger,
                                 "latency_ms": run_.latency_ms, "summary": summary})
    return {**data, "mode": mode, "run_id": str(run_.id), "guard": problems, "checked_at": f["today"]}


def latest(session: Session, shop_id: uuid.UUID) -> dict[str, dict]:
    """The newest check per challan number for a shop."""
    out: dict[str, dict] = {}
    for r in session.scalars(select(AgentRun).where(AgentRun.agent == "compliance", AgentRun.shop_id == shop_id,
                                                    AgentRun.status == "done").order_by(AgentRun.started_at.desc())):
        n = (r.output or {}).get("challan_number")
        if n and n not in out:
            out[n] = {"ok": r.output.get("ok"), "issues": r.output.get("issues", []),
                      "reminders": r.output.get("reminders", []), "mode": r.mode, "run_id": str(r.id),
                      "checked_at": r.started_at.isoformat() if r.started_at else None}
    return out
