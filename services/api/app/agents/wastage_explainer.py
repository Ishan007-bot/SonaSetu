"""Wastage Explainer (build.md 7.4, 5.5; M9): numbers in, a short neutral explanation and one next step out.

Code computes every figure (mass balance, usual range, allowance, flags) and hands them over as strings. The Lyzr
agent only words them in the reader's language. A guard then checks the answer: every number in it must be one of
the numbers we gave, and no word of blame may appear. If the answer fails, or Lyzr is unreachable, a template in
the same language says the same thing. Answers are cached per order, language and numbers.
"""
from __future__ import annotations

import re
import time
import uuid
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import events
from app.agents import lyzr_client
from app.agents.contracts import WastageExplanation
from app.domain import wastage
from app.models import AgentRun, AgentStep, Order, Shop

LANGS = ("en", "hi", "bn", "kn")
BLAME = ["theft", "thief", "steal", "stole", "stolen", "chori", "chor ", "fraud", "cheat", "dishonest", "suspicious",
         "suspect", "pilfer", "चोरी", "चोर", "धोखा", "बेईमान", "চুরি", "চোর", "প্রতারণা", "ঠকা", "ಕಳ್ಳತನ", "ಕಳ್ಳ",
         "ಮೋಸ", "ವಂಚನೆ"]
_DIGITS = str.maketrans("०१२३४५६७८९০১২৩৪৫৬৭৮৯೦೧೨೩೪೫೬೭೮೯", "0123456789" * 3)
_NUM = re.compile(r"\d+(?:\.\d+)?")
SCRIPTS = {"hi": ("\u0900", "\u097f"), "bn": ("\u0980", "\u09ff"), "kn": ("\u0c80", "\u0cff")}

PROCESS_NAME = {
    "en": {"casting": "casting", "filigree": "filigree", "stone_setting": "stone-setting", "chain": "chain"},
    "hi": {"casting": "कास्टिंग", "filigree": "फिलिग्री", "stone_setting": "स्टोन सेटिंग", "chain": "चेन"},
    "bn": {"casting": "কাস্টিং", "filigree": "ফিলিগ্রি", "stone_setting": "স্টোন সেটিং", "chain": "চেইন"},
    "kn": {"casting": "ಕಾಸ್ಟಿಂಗ್", "filigree": "ಫಿಲಿಗ್ರಿ", "stone_setting": "ಸ್ಟೋನ್ ಸೆಟ್ಟಿಂಗ್", "chain": "ಚೈನ್"},
}
OWNER = {"en": {"karigar": "the karigar", "jeweller": "the jeweller", "split": "both, as agreed"},
         "hi": {"karigar": "कारीगर", "jeweller": "जौहरी", "split": "दोनों (तय हिस्से में)"},
         "bn": {"karigar": "কারিগর", "jeweller": "জুয়েলার", "split": "দুজনেরই (ঠিক করা ভাগে)"},
         "kn": {"karigar": "ಕಾರಿಗರ್", "jeweller": "ಆಭರಣ ವ್ಯಾಪಾರಿ", "split": "ಇಬ್ಬರಿಗೂ (ಒಪ್ಪಿದ ಪಾಲಿನಂತೆ)"}}

T = {  # the same three messages, in each language; {x} are the given numbers
    "en": {
        "head": "{code}: {issued} g of fine gold went out; {piece} g came back as the piece and {scrap} g as scrap.",
        "recovered": " The refiner has traced {recovered} g of the dust back to this order.",
        "outside": " {unexplained} g ({upct}%) is not accounted for yet, which is outside the usual range of {low}-{high}% for this karigar's {process} work.",
        "allowance": " {loss} g ({pct}%) was lost in making: within the usual range of {low}-{high}%, but above the agreed allowance of {allow}%.",
        "within": " {loss} g ({pct}%) was lost in making, within the usual range of {low}-{high}%.",
        "sweep": " Sweepings belong to {owner} under the agreed terms.",
        "next_outside": "Weigh the sweepings from this job and send them with the next refiner lot, then talk it through with the karigar.",
        "next_allowance": "Review the {allow}% allowance with the karigar: it is a question of the terms, not of the work.",
        "next_within": "Nothing to check. Sweepings go to the refiner as usual.",
    },
    "hi": {
        "head": "{code}: {issued} ग्राम शुद्ध सोना दिया गया; {piece} ग्राम गहने में और {scrap} ग्राम स्क्रैप के रूप में वापस आया।",
        "recovered": " रिफाइनर ने धूल में से {recovered} ग्राम इस ऑर्डर का निकाला है।",
        "outside": " {unexplained} ग्राम ({upct}%) का हिसाब अभी नहीं मिला; यह इस कारीगर के {process} काम की सामान्य सीमा {low}-{high}% से बाहर है।",
        "allowance": " बनाने में {loss} ग्राम ({pct}%) घटा: सामान्य सीमा {low}-{high}% के अंदर, पर तय छूट {allow}% से ज़्यादा।",
        "within": " बनाने में {loss} ग्राम ({pct}%) घटा, जो सामान्य सीमा {low}-{high}% के अंदर है।",
        "sweep": " तय शर्तों के हिसाब से झाड़न {owner} की है।",
        "next_outside": "इस काम की झाड़न तौलकर अगली रिफाइनर लॉट के साथ भेजें, फिर कारीगर से बात करें।",
        "next_allowance": "कारीगर के साथ {allow}% की छूट पर दोबारा बात करें: यह शर्तों का सवाल है, काम का नहीं।",
        "next_within": "कुछ जाँचना नहीं है। झाड़न हमेशा की तरह रिफाइनर को जाएगी।",
    },
    "bn": {
        "head": "{code}: {issued} গ্রাম খাঁটি সোনা দেওয়া হয়েছিল; {piece} গ্রাম গয়না হয়ে আর {scrap} গ্রাম স্ক্র্যাপ হয়ে ফিরেছে।",
        "recovered": " রিফাইনার ধুলো থেকে {recovered} গ্রাম এই অর্ডারের বলে খুঁজে পেয়েছে।",
        "outside": " {unexplained} গ্রাম ({upct}%)-এর হিসাব এখনও মেলেনি; এটা এই কারিগরের {process} কাজের স্বাভাবিক সীমা {low}-{high}%-এর বাইরে।",
        "allowance": " তৈরিতে {loss} গ্রাম ({pct}%) কমেছে: স্বাভাবিক সীমা {low}-{high}%-এর মধ্যে, তবে ঠিক করা ছাড় {allow}%-এর বেশি।",
        "within": " তৈরিতে {loss} গ্রাম ({pct}%) কমেছে, যা স্বাভাবিক সীমা {low}-{high}%-এর মধ্যে।",
        "sweep": " ঠিক করা শর্ত অনুযায়ী ঝাড়ন {owner}-এর।",
        "next_outside": "এই কাজের ঝাড়ন ওজন করে পরের রিফাইনার লটের সঙ্গে পাঠান, তারপর কারিগরের সঙ্গে কথা বলুন।",
        "next_allowance": "কারিগরের সঙ্গে {allow}% ছাড় নিয়ে আবার কথা বলুন: এটা শর্তের প্রশ্ন, কাজের নয়।",
        "next_within": "কিছু দেখার নেই। ঝাড়ন যথারীতি রিফাইনারে যাবে।",
    },
    "kn": {
        "head": "{code}: {issued} ಗ್ರಾಂ ಶುದ್ಧ ಚಿನ್ನ ಕೊಡಲಾಯಿತು; {piece} ಗ್ರಾಂ ಆಭರಣವಾಗಿ ಮತ್ತು {scrap} ಗ್ರಾಂ ಸ್ಕ್ರ್ಯಾಪ್ ಆಗಿ ವಾಪಸ್ ಬಂತು.",
        "recovered": " ರಿಫೈನರ್ ಧೂಳಿನಿಂದ {recovered} ಗ್ರಾಂ ಈ ಆರ್ಡರ್‌ನದೆಂದು ಪತ್ತೆ ಮಾಡಿದ್ದಾರೆ.",
        "outside": " {unexplained} ಗ್ರಾಂ ({upct}%) ಲೆಕ್ಕ ಇನ್ನೂ ಸಿಕ್ಕಿಲ್ಲ; ಇದು ಈ ಕಾರಿಗರ್‌ನ {process} ಕೆಲಸದ ಸಾಮಾನ್ಯ ಮಿತಿ {low}-{high}% ಗಿಂತ ಹೊರಗಿದೆ.",
        "allowance": " ತಯಾರಿಕೆಯಲ್ಲಿ {loss} ಗ್ರಾಂ ({pct}%) ಕಡಿಮೆಯಾಯಿತು: ಸಾಮಾನ್ಯ ಮಿತಿ {low}-{high}% ಒಳಗೆ, ಆದರೆ ಒಪ್ಪಿದ ರಿಯಾಯಿತಿ {allow}% ಗಿಂತ ಹೆಚ್ಚು.",
        "within": " ತಯಾರಿಕೆಯಲ್ಲಿ {loss} ಗ್ರಾಂ ({pct}%) ಕಡಿಮೆಯಾಯಿತು, ಇದು ಸಾಮಾನ್ಯ ಮಿತಿ {low}-{high}% ಒಳಗಿದೆ.",
        "sweep": " ಒಪ್ಪಿದ ಷರತ್ತಿನಂತೆ ಕಸದ ಧೂಳು {owner} ಅವರದು.",
        "next_outside": "ಈ ಕೆಲಸದ ಧೂಳನ್ನು ತೂಕ ಮಾಡಿ ಮುಂದಿನ ರಿಫೈನರ್ ಲಾಟ್ ಜೊತೆ ಕಳುಹಿಸಿ, ನಂತರ ಕಾರಿಗರ್ ಜೊತೆ ಮಾತನಾಡಿ.",
        "next_allowance": "ಕಾರಿಗರ್ ಜೊತೆ {allow}% ರಿಯಾಯಿತಿ ಬಗ್ಗೆ ಮತ್ತೆ ಮಾತನಾಡಿ: ಇದು ಷರತ್ತಿನ ಪ್ರಶ್ನೆ, ಕೆಲಸದ್ದಲ್ಲ.",
        "next_within": "ಏನೂ ಪರಿಶೀಲಿಸಬೇಕಿಲ್ಲ. ಧೂಳು ಎಂದಿನಂತೆ ರಿಫೈನರ್‌ಗೆ ಹೋಗುತ್ತದೆ.",
    },
}


def _g(mg: int) -> str:
    return f"{mg / 1000:.3f}"


def _pct(ppt: int | None) -> str | None:
    return None if ppt is None else f"{ppt / 10:.1f}"


def facts(order: Order, a: dict, lang: str) -> dict:
    """Everything the explainer may say, as strings, computed here."""
    b, r = a["balance"], a["range"] or {}
    return {
        "language": lang, "order_code": order.code, "process": order.process,
        "issued_g": _g(b["issued"]), "piece_g": _g(b["piece"]), "scrap_g": _g(b["scrap"]),
        "recovered_g": _g(b["recovered"]), "observed_loss_g": _g(b["observed_loss"]),
        "unexplained_g": _g(b["unexplained"]), "wastage_pct": _pct(b["wastage_ppt"]),
        "unexplained_pct": _pct(b["unexplained_ppt"]),
        "usual_low_pct": _pct(r.get("low_ppt")), "usual_typical_pct": _pct(r.get("typical_ppt")),
        "usual_high_pct": _pct(r.get("high_ppt")), "allowance_pct": _pct(a["allowance_ppt"]),
        "flags": a["flags"], "sweepings_owner": a["sweepings_owner"],
    }


def fallback(f: dict) -> dict:
    lang = f["language"] if f["language"] in T else "en"
    t, flags = T[lang], f["flags"]
    kw = {"code": f["order_code"], "issued": f["issued_g"], "piece": f["piece_g"], "scrap": f["scrap_g"],
          "recovered": f["recovered_g"], "loss": f["observed_loss_g"], "pct": f["wastage_pct"],
          "unexplained": f["unexplained_g"], "upct": f["unexplained_pct"], "low": f["usual_low_pct"],
          "high": f["usual_high_pct"], "allow": f["allowance_pct"],
          "process": PROCESS_NAME[lang].get(f["process"], f["process"]),
          "owner": OWNER[lang].get(f["sweepings_owner"] or "", "")}
    text = t["head"]
    if f["recovered_g"] != "0.000":
        text += t["recovered"]
    kind = "outside" if "outside_usual_range" in flags else "allowance" if "above_allowance" in flags else "within"
    text += t[kind]
    if f["sweepings_owner"] and f["observed_loss_g"] != "0.000":
        text += t["sweep"]
    return {"explanation": text.format(**kw), "next_step": t[f"next_{kind}"].format(**kw), "tone_check": "neutral"}


def _numbers(f: dict) -> set[Decimal]:
    out = set()
    for v in f.values():
        try:
            if isinstance(v, str):
                out.add(Decimal(v))
        except InvalidOperation:
            pass
    return out


def check(answer: dict, f: dict) -> list[str]:
    """Problems with an answer: a number we did not give, a word of blame, the wrong verdict."""
    problems = []
    text = f"{answer.get('explanation', '')} {answer.get('next_step', '')}"
    low = text.lower()
    allowed = _numbers(f)
    for n in _NUM.findall(text.translate(_DIGITS).replace(f["order_code"], " ")):   # the code's digits are not figures
        if Decimal(n) not in allowed:
            problems.append(f"number {n} is not one of the given figures")
    for w in BLAME:
        if w in low:
            problems.append(f"word of blame: {w.strip()}")
    script = SCRIPTS.get(f["language"])
    if script:                                           # answered in the reader's script, not in English
        own = sum(1 for ch in text if script[0] <= ch <= script[1])
        latin = sum(1 for ch in text if ch.isascii() and ch.isalpha())
        if own < 0.7 * (own + latin):
            problems.append(f"not written in the {f['language']} script")
    if "outside_usual_range" in f["flags"] and f["usual_high_pct"] and f["usual_high_pct"] not in text.translate(_DIGITS):
        problems.append("does not give the usual range")
    return problems


def _cached(session: Session, order_id, f: dict) -> AgentRun | None:
    for run in session.scalars(select(AgentRun).where(AgentRun.agent == "wastage_explainer",
                                                      AgentRun.order_id == order_id)
                               .order_by(AgentRun.started_at.desc()).limit(8)):
        if run.input == f and run.output and run.output.get("explanation"):
            return run
    return None


def explain(session: Session, order: Order, lang: str | None = None, *, trigger: str = "ledger.RETURN_PIECE",
            fresh: bool = False) -> dict:
    a = wastage.assess(session, order)
    if lang not in LANGS:
        shop = session.get(Shop, order.shop_id)
        lang = shop.language if shop and shop.language in LANGS else "en"
    f = facts(order, a, lang)
    if not a["returned"]:
        return {"assessment": a, "facts": f, "explanation": None, "next_step": None, "mode": None, "run_id": None}
    hit = None if fresh else _cached(session, order.id, f)
    if hit is not None:
        return {"assessment": a, "facts": f, **{k: hit.output[k] for k in ("explanation", "next_step")},
                "mode": hit.mode, "run_id": str(hit.id), "guard": hit.output.get("guard", []), "cached": True}

    t0 = time.perf_counter()
    run = AgentRun(id=uuid.uuid4(), agent="wastage_explainer", trigger=trigger, order_id=order.id, input=f,
                   shop_id=order.shop_id, status="running", started_at=datetime.now(timezone.utc))
    session.add(run)
    session.commit()
    events.publish("agent.run", {"run_id": str(run.id), "agent": "wastage_explainer", "trigger": trigger,
                                 "order_code": order.code, "status": "running", "shop_id": str(order.shop_id)})
    res = lyzr_client.chat("wastage_explainer", f, session_id=f"wastage-{run.id}", user_id=f"sonasetu:{order.shop_id}",
                           contract=WastageExplanation, fallback=fallback)
    out, guard, mode = res.data, check(res.data, f), res.mode
    if guard and mode != "fallback":
        out, mode = fallback(f), "fallback"
    run = session.get(AgentRun, run.id)
    run.output = {**{k: out[k] for k in ("explanation", "next_step")}, "guard": guard, "error": res.error}
    run.mode, run.ok, run.status = mode, True, "done"
    run.latency_ms = int((time.perf_counter() - t0) * 1000)
    run.finished_at = datetime.now(timezone.utc)
    session.add(AgentStep(run_id=run.id, tool="wastage.assess", args={"order_code": order.code},
                          result={"flags": a["flags"], "range": a["range"], "wastage_pct": f["wastage_pct"]}))
    session.add(AgentStep(run_id=run.id, tool=f"{'lyzr' if res.mode == 'live' else res.mode}.wastage_explainer",
                          args={"language": lang}, result={"error": res.error, "ms": res.latency_ms}))
    if guard:
        session.add(AgentStep(run_id=run.id, tool="guard", args={}, result={"rejected": guard,
                                                                              "used": "template"}))
    session.commit()
    events.publish("agent.run", {"run_id": str(run.id), "agent": "wastage_explainer", "mode": mode, "status": "done",
                                 "order_code": order.code, "shop_id": str(order.shop_id), "ok": True,
                                 "trigger": trigger, "latency_ms": run.latency_ms,
                                 "summary": out["explanation"][:200]})
    return {"assessment": a, "facts": f, "explanation": out["explanation"], "next_step": out["next_step"],
            "mode": mode, "run_id": str(run.id), "guard": guard, "cached": False}
