"""Settlement Agent (build.md 5.8, 7.4; M11): lines computed by code in, one plain reason per line out.

The agent gets the lines and the terms as strings and words them for the jeweller (English) and the karigar (their
language), plus a short spoken summary. It never changes an amount: a guard rejects any number that is not one we
gave, a missing line, or a karigar text in the wrong script. If the answer fails, or Lyzr is unreachable, templates
in the same languages say the same thing. The question put to the karigar ("say haan to approve") is always ours.
"""
from __future__ import annotations

import re
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy.orm import Session

from app import events
from app.agents import lyzr_client
from app.agents.contracts import SettlementReasons
from app.models import AgentRun, AgentStep, Order

LANGS = ("en", "hi", "bn", "kn")
SCRIPTS = {"hi": ("ऀ", "ॿ"), "bn": ("ঀ", "৿"), "kn": ("ಀ", "೿")}
_DIGITS = str.maketrans("०१२३४५६७८९০১২৩৪৫৬৭৮৯೦೧೨೩೪೫೬೭೮೯", "0123456789" * 3)
_NUM = re.compile(r"\d+(?:\.\d+)?")

JEWELLER = {
    "LABOUR": "Labour at ₹{rate} per g on {piece} g of fine gold in the piece: ₹{labour}.",
    "LABOUR_PIECE": "Labour at ₹{rate} per piece for {pieces} piece(s): ₹{labour}.",
    "GST_5PCT_ON_JOBWORK": "GST at 5% on the job-work charge of ₹{labour}: ₹{gst}.",
    "WASTAGE_WITHIN_ALLOWANCE_MG": "{within} g lost in making is within the agreed {allow}% allowance, so nothing is charged for it.",
    "EXCESS_LOSS_FOR_DISCUSSION_MG": "{excess} g beyond the allowance is not deducted. Talk it through with the karigar, or ask a Café operator.",
}
KARIGAR = {
    "en": dict(JEWELLER, EXCESS_LOSS_FOR_DISCUSSION_MG="{excess} g beyond the allowance is not deducted. The jeweller will talk it through with you."),
    "hi": {
        "LABOUR": "गहने के {piece} ग्राम शुद्ध सोने पर ₹{rate} प्रति ग्राम मजदूरी: ₹{labour}।",
        "LABOUR_PIECE": "{pieces} नग पर ₹{rate} प्रति नग मजदूरी: ₹{labour}।",
        "GST_5PCT_ON_JOBWORK": "₹{labour} की मजदूरी पर 5% GST: ₹{gst}।",
        "WASTAGE_WITHIN_ALLOWANCE_MG": "बनाने में घटा {within} ग्राम तय {allow}% छूट के अंदर है, इसका कुछ नहीं कटा।",
        "EXCESS_LOSS_FOR_DISCUSSION_MG": "छूट से ऊपर का {excess} ग्राम काटा नहीं गया है। सेठ जी आपसे बात करेंगे।",
    },
    "bn": {
        "LABOUR": "গয়নার {piece} গ্রাম খাঁটি সোনায় গ্রাম প্রতি ₹{rate} মজুরি: ₹{labour}।",
        "LABOUR_PIECE": "{pieces}টি গয়নায় প্রতিটি ₹{rate} মজুরি: ₹{labour}।",
        "GST_5PCT_ON_JOBWORK": "₹{labour} মজুরির উপর 5% GST: ₹{gst}।",
        "WASTAGE_WITHIN_ALLOWANCE_MG": "তৈরিতে কমা {within} গ্রাম ঠিক করা {allow}% ছাড়ের মধ্যে, এর জন্য কিছু কাটা হয়নি।",
        "EXCESS_LOSS_FOR_DISCUSSION_MG": "ছাড়ের বেশি {excess} গ্রাম কাটা হয়নি। শেঠজি আপনার সঙ্গে কথা বলবেন।",
    },
    "kn": {
        "LABOUR": "ಆಭರಣದ {piece} ಗ್ರಾಂ ಶುದ್ಧ ಚಿನ್ನಕ್ಕೆ ಗ್ರಾಂಗೆ ₹{rate} ಕೂಲಿ: ₹{labour}.",
        "LABOUR_PIECE": "{pieces} ಆಭರಣಕ್ಕೆ ಒಂದಕ್ಕೆ ₹{rate} ಕೂಲಿ: ₹{labour}.",
        "GST_5PCT_ON_JOBWORK": "₹{labour} ಕೂಲಿಯ ಮೇಲೆ 5% GST: ₹{gst}.",
        "WASTAGE_WITHIN_ALLOWANCE_MG": "ತಯಾರಿಕೆಯಲ್ಲಿ ಕಡಿಮೆಯಾದ {within} ಗ್ರಾಂ ಒಪ್ಪಿದ {allow}% ರಿಯಾಯಿತಿಯ ಒಳಗಿದೆ, ಅದಕ್ಕೆ ಏನೂ ಕಡಿತವಿಲ್ಲ.",
        "EXCESS_LOSS_FOR_DISCUSSION_MG": "ರಿಯಾಯಿತಿಗಿಂತ ಹೆಚ್ಚಿನ {excess} ಗ್ರಾಂ ಕಡಿತ ಮಾಡಿಲ್ಲ. ಸೇಠ್ ಅವರು ನಿಮ್ಮ ಜೊತೆ ಮಾತಾಡ್ತಾರೆ.",
    },
}
SUMMARY = {
    "en": "{code}: your labour is ₹{labour} plus GST ₹{gst}, total ₹{total}.",
    "hi": "{code}: आपकी मजदूरी ₹{labour} और GST ₹{gst}, कुल ₹{total}।",
    "bn": "{code}: আপনার মজুরি ₹{labour}, সঙ্গে GST ₹{gst}, মোট ₹{total}।",
    "kn": "{code}: ನಿಮ್ಮ ಕೂಲಿ ₹{labour}, ಜೊತೆಗೆ GST ₹{gst}, ಒಟ್ಟು ₹{total}.",
}


def rupees(paise: int) -> str:
    return f"{paise / 100:.2f}"


def facts(order: Order, c: dict, lang: str) -> dict:
    """Everything the agent may say, as strings, computed by code."""
    t, b = c["terms"], c["balance"]
    per_g = bool(t["labour_rate_paise_per_g"])
    return {
        "order_code": order.code, "process": order.process, "karigar_language": lang, "jeweller_language": "en",
        "lines": [{"code": l["code"], **({"rupees": rupees(l["paise"])} if "paise" in l else {"grams": f"{l['mg'] / 1000:.3f}"})}
                  for l in c["lines"]],
        "labour_basis": "per_gram" if per_g else "per_piece",
        "rate_rupees": rupees(t["labour_rate_paise_per_g"] if per_g else (t["labour_rate_paise_per_piece"] or 0)),
        "pieces": str(order.pieces or 1), "piece_fine_g": f"{b['piece'] / 1000:.3f}",
        "allowance_pct": f"{(t['wastage_allowance_ppt'] or 0) / 10:.1f}",
        "total_rupees": rupees(c["total_paise"]),
    }


def _kw(f: dict) -> dict:
    by = {l["code"]: l for l in f["lines"]}
    return {"code": f["order_code"], "rate": f["rate_rupees"], "piece": f["piece_fine_g"], "pieces": f["pieces"],
            "labour": by["LABOUR"]["rupees"], "gst": by["GST_5PCT_ON_JOBWORK"]["rupees"], "total": f["total_rupees"],
            "allow": f["allowance_pct"], "within": by.get("WASTAGE_WITHIN_ALLOWANCE_MG", {}).get("grams", "0.000"),
            "excess": by.get("EXCESS_LOSS_FOR_DISCUSSION_MG", {}).get("grams", "0.000")}


def fallback(f: dict) -> dict:
    lang = f["karigar_language"] if f["karigar_language"] in LANGS else "en"
    kw = _kw(f)
    key = lambda code: "LABOUR_PIECE" if code == "LABOUR" and f["labour_basis"] == "per_piece" else code  # noqa: E731
    return {"reasons": [{"code": l["code"], "jeweller": JEWELLER[key(l["code"])].format(**kw),
                         "karigar": KARIGAR[lang][key(l["code"])].format(**kw)} for l in f["lines"]],
            "summary_karigar_voice": SUMMARY[lang].format(**kw)}


def _numbers(f: dict) -> set[Decimal]:
    out: set[Decimal] = {Decimal(5)}                       # "5% GST" is part of the line's name
    def add(v):
        try:
            out.add(Decimal(str(v)))
        except InvalidOperation:
            pass
    for k, v in f.items():
        if isinstance(v, str):
            add(v)
    for l in f["lines"]:
        for v in l.values():
            add(v)
    return out


def check(answer: dict, f: dict) -> list[str]:
    problems = []
    allowed = _numbers(f)
    codes = [l["code"] for l in f["lines"]]
    got = {r.get("code"): r for r in answer.get("reasons", [])}
    if sorted(got) != sorted(codes):
        problems.append(f"lines {sorted(got)} != {sorted(codes)}")
    lang = f["karigar_language"]
    texts = [answer.get("summary_karigar_voice", "")] + [f"{r.get('jeweller', '')} {r.get('karigar', '')}" for r in got.values()]
    for t in texts:
        for n in _NUM.findall(t.translate(_DIGITS).replace(f["order_code"], "").replace(",", "")):
            if Decimal(n) not in allowed:
                problems.append(f"number {n} was not given")
    if lang in SCRIPTS:
        lo, hi = SCRIPTS[lang]
        for t in [answer.get("summary_karigar_voice", "")] + [r.get("karigar", "") for r in got.values()]:
            letters = [ch for ch in t if ch.isalpha()]
            if letters and sum(lo <= ch <= hi for ch in letters) < 0.5 * len(letters):
                problems.append("karigar text not in the karigar's script")
                break
    exc = got.get("EXCESS_LOSS_FOR_DISCUSSION_MG")
    if exc and re.search(r"\bdeduct(ed)?\b", exc.get("jeweller", ""), re.I) and not re.search(r"\bnot\b|n't", exc.get("jeweller", ""), re.I):
        problems.append("excess loss must be said to be not deducted")
    return problems


def reasons(session: Session, order: Order, c: dict, lang: str, *, trigger: str = "settlement.draft") -> dict:
    f = facts(order, c, lang)
    t0 = time.perf_counter()
    run = AgentRun(id=uuid.uuid4(), agent="settlement", trigger=trigger, order_id=order.id, shop_id=order.shop_id,
                   input=f, status="running", started_at=datetime.now(timezone.utc))
    session.add(run)
    session.commit()
    events.publish("agent.run", {"run_id": str(run.id), "agent": "settlement", "trigger": trigger, "status": "running",
                                 "order_code": order.code, "shop_id": str(order.shop_id)})
    res = lyzr_client.chat("settlement", f, session_id=f"settle-{run.id}", user_id=f"sonasetu:{order.shop_id}",
                           contract=SettlementReasons, fallback=lambda _m: fallback(f))
    data, problems = res.data, check(res.data, f) if res.mode != "fallback" else []
    mode = res.mode
    if problems:
        data, mode = fallback(f), "fallback"
    run.output, run.mode = {**data, "guard": problems, "error": res.error}, mode
    run.ok, run.status = True, "done"
    run.latency_ms = int((time.perf_counter() - t0) * 1000)
    session.add(AgentStep(run_id=run.id, tool="compute_settlement", args={"order_code": order.code},
                          result={"lines": c["lines"], "total_paise": c["total_paise"]}))
    session.add(AgentStep(run_id=run.id, tool=f"{'lyzr' if res.mode == 'live' else res.mode}.settlement",
                          args={"language": lang}, result={"error": res.error, "ms": res.latency_ms}))
    if problems:
        session.add(AgentStep(run_id=run.id, tool="guard", args={}, result={"rejected": problems}))
    session.commit()
    events.publish("agent.run", {"run_id": str(run.id), "agent": "settlement", "mode": mode, "status": "done",
                                 "order_code": order.code, "shop_id": str(order.shop_id), "ok": True, "trigger": trigger,
                                 "latency_ms": run.latency_ms, "summary": data["summary_karigar_voice"]})
    return {**data, "mode": mode, "run_id": str(run.id), "guard": problems}
