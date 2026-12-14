"""The karigar's side of the conversation (build.md 9; M8). The simulator and WhatsApp (P1) both end here.

An outbound message can wait for an answer (messages.meta.await):
    confirm_entry    "issue_notice" / "confirm_reminder": the karigar's yes confirms that ledger entry
    confirm_dispute  our read-back of a different weight: yes records the dispute, no asks for the weight again

Every inbound note goes through the Voice Intent Agent (M6) with the order it answers as context, then:
    yes (or the same weight)        -> confirmation 'confirmed' + spoken receipt
    a different weight              -> read it back and ask (never written before the karigar says yes)
    yes to the read-back            -> confirmation 'disputed' + the jeweller is told, with both figures
    delay / progress / payment ...  -> a short acknowledgement + a note to the jeweller
Figures in every reply come from the ledger or from the number the karigar said (checked by the guard).
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import events
from app.agents import tools
from app.agents import voice_intent as vi
from app.models import Confirmation, Karigar, LedgerEntry, Message, Order, User

LANGS = ("hi", "bn", "kn", "en")
AWAIT_WINDOW = timedelta(days=7)

REPLIES: dict[str, dict[str, str]] = {
    "confirm_receipt": {
        "hi": "{name} जी, {code} का {grams} ग्राम सोना आपकी 'हाँ' के साथ दर्ज हो गया। धन्यवाद।",
        "bn": "{name} জি, {code}-এর {grams} গ্রাম সোনা আপনার 'হ্যাঁ'-সহ খাতায় উঠে গেছে। ধন্যবাদ।",
        "kn": "{name} ಜೀ, {code}ದ {grams} ಗ್ರಾಂ ಚಿನ್ನ ನಿಮ್ಮ 'ಹೌದು' ಜೊತೆ ದಾಖಲಾಗಿದೆ. ಧನ್ಯವಾದ.",
        "en": "{name} ji, {grams} g of gold for {code} is recorded with your yes. Thank you.",
    },
    "already_confirmed": {
        "hi": "{code} का {grams} ग्राम पहले ही आपकी 'हाँ' से दर्ज है। धन्यवाद।",
        "bn": "{code}-এর {grams} গ্রাম আগেই আপনার 'হ্যাঁ'-সহ লেখা আছে। ধন্যবাদ।",
        "kn": "{code}ದ {grams} ಗ್ರಾಂ ಈಗಾಗಲೇ ನಿಮ್ಮ 'ಹೌದು' ಜೊತೆ ದಾಖಲಾಗಿದೆ. ಧನ್ಯವಾದ.",
        "en": "{code}: {grams} g is already recorded with your yes. Thank you.",
    },
    "dispute_check": {
        "hi": "{code}: आप {said} ग्राम बता रहे हैं, खाते में {grams} ग्राम है। क्या आपको {said} ग्राम मिला? 'हाँ' या 'नहीं' बोलिए।",
        "bn": "{code}: আপনি {said} গ্রাম বলছেন, খাতায় {grams} গ্রাম লেখা। আপনি কি {said} গ্রাম পেয়েছেন? 'হ্যাঁ' বা 'না' বলুন।",
        "kn": "{code}: ನೀವು {said} ಗ್ರಾಂ ಅಂತೀರಿ, ಖಾತೆಯಲ್ಲಿ {grams} ಗ್ರಾಂ ಇದೆ. ನಿಮಗೆ {said} ಗ್ರಾಂ ಸಿಕ್ಕಿತಾ? 'ಹೌದು' ಅಥವಾ 'ಇಲ್ಲ' ಅನ್ನಿ.",
        "en": "{code}: you say {said} g; the book says {grams} g. Did you receive {said} g? Say yes or no.",
    },
    "dispute_logged": {
        "hi": "ठीक है, {code} पर आपका {said} ग्राम दर्ज किया और सेठ जी को बता दिया। वे आपसे बात करेंगे।",
        "bn": "ঠিক আছে, {code}-এ আপনার {said} গ্রাম লিখে রাখলাম আর শেঠজিকে জানালাম। উনি আপনার সঙ্গে কথা বলবেন।",
        "kn": "ಸರಿ, {code}ಗೆ ನಿಮ್ಮ {said} ಗ್ರಾಂ ದಾಖಲಿಸಿ ಸೇಠ್ ಅವರಿಗೆ ತಿಳಿಸಿದ್ದೇವೆ. ಅವರು ನಿಮ್ಮ ಜೊತೆ ಮಾತಾಡ್ತಾರೆ.",
        "en": "Noted: {said} g for {code}, and the jeweller has been told. They will talk to you.",
    },
    "ask_weight": {
        "hi": "{code} का सोना कितने ग्राम मिला? वज़न बोल दीजिए।",
        "bn": "{code}-এর সোনা কত গ্রাম পেলেন? ওজনটা বলুন।",
        "kn": "{code} ಚಿನ್ನ ಎಷ್ಟು ಗ್ರಾಂ ಸಿಕ್ಕಿತು? ತೂಕ ಹೇಳಿ.",
        "en": "How many grams of gold did you receive for {code}? Please say the weight.",
    },
    "ack_delay_days": {
        "hi": "ठीक है, {code} में {days} दिन और। सेठ जी को बता दिया।",
        "bn": "ঠিক আছে, {code}-এ আরও {days} দিন। শেঠজিকে জানিয়ে দিলাম।",
        "kn": "ಸರಿ, {code}ಗೆ ಇನ್ನೂ {days} ದಿನ. ಸೇಠ್ ಅವರಿಗೆ ತಿಳಿಸಿದ್ದೇವೆ.",
        "en": "Okay, {days} more days for {code}. The jeweller has been told.",
    },
    "ack_delay": {
        "hi": "ठीक है, {code} में देर की बात सेठ जी को बता दी।",
        "bn": "ঠিক আছে, {code}-এর দেরির কথা শেঠজিকে জানিয়ে দিলাম।",
        "kn": "ಸರಿ, {code} ತಡ ಆಗೋ ವಿಷಯ ಸೇಠ್ ಅವರಿಗೆ ತಿಳಿಸಿದ್ದೇವೆ.",
        "en": "Okay, the jeweller knows {code} will be late.",
    },
    "ack_progress": {
        "hi": "धन्यवाद, {code} के काम की खबर सेठ जी को दे दी।",
        "bn": "ধন্যবাদ, {code}-এর কাজের খবর শেঠজিকে দিয়ে দিলাম।",
        "kn": "ಧನ್ಯವಾದ, {code} ಕೆಲಸದ ಸುದ್ದಿ ಸೇಠ್ ಅವರಿಗೆ ತಿಳಿಸಿದ್ದೇವೆ.",
        "en": "Thank you, the jeweller has your update on {code}.",
    },
    "ack_payment": {
        "hi": "आपकी मजदूरी का हिसाब बनते ही आपको सुनाकर पूछेंगे। धन्यवाद।",
        "bn": "আপনার মজুরির হিসাব তৈরি হলেই আপনাকে শুনিয়ে জিজ্ঞেস করব। ধন্যবাদ।",
        "kn": "ನಿಮ್ಮ ಕೂಲಿ ಲೆಕ್ಕ ಆದ ತಕ್ಷಣ ಕೇಳಿಸಿ ಕೇಳ್ತೇವೆ. ಧನ್ಯವಾದ.",
        "en": "As soon as your labour account is ready we will read it to you and ask. Thank you.",
    },
    "ack_settlement": {
        "hi": "हिसाब अभी तैयार नहीं है। तैयार होते ही आपको सुनाकर पूछेंगे।",
        "bn": "হিসাব এখনও তৈরি হয়নি। তৈরি হলেই আপনাকে শুনিয়ে জিজ্ঞেস করব।",
        "kn": "ಲೆಕ್ಕ ಇನ್ನೂ ಸಿದ್ಧವಾಗಿಲ್ಲ. ಆದ ತಕ್ಷಣ ಕೇಳಿಸಿ ಕೇಳ್ತೇವೆ.",
        "en": "The account is not ready yet. We will read it to you and ask as soon as it is.",
    },
    "settlement_question": {
        "hi": "{excess}मंज़ूर हो तो 'हाँ' बोलिए, कुछ गलत हो तो 'नहीं'।",
        "bn": "{excess}রাজি থাকলে 'হ্যাঁ' বলুন, কিছু ভুল হলে 'না'।",
        "kn": "{excess}ಒಪ್ಪಿಗೆ ಇದ್ದರೆ 'ಹೌದು' ಅನ್ನಿ, ಏನಾದರೂ ತಪ್ಪಿದ್ದರೆ 'ಇಲ್ಲ'.",
        "en": "{excess}Say haan to approve, or na if something is wrong.",
    },
    "settlement_excess": {
        "hi": "{excess} ग्राम की घटत काटी नहीं गई है, सेठ जी आपसे बात करेंगे। ",
        "bn": "{excess} গ্রাম ঘাটতি কাটা হয়নি, শেঠজি আপনার সঙ্গে কথা বলবেন। ",
        "kn": "{excess} ಗ್ರಾಂ ಕೊರತೆಯನ್ನು ಕಡಿತ ಮಾಡಿಲ್ಲ, ಸೇಠ್ ಅವರು ನಿಮ್ಮ ಜೊತೆ ಮಾತಾಡ್ತಾರೆ. ",
        "en": "{excess} g of loss is not deducted; the jeweller will talk it through with you. ",
    },
    "settlement_approved": {
        "hi": "दर्ज हुआ: {code} के ₹{total} आपने मंज़ूर किए। सेठ जी के मंज़ूर करने पर भुगतान होगा।",
        "bn": "লেখা হলো: {code}-এর ₹{total} আপনি মেনে নিলেন। শেঠজি মানলেই টাকা দেওয়া হবে।",
        "kn": "ದಾಖಲಾಯಿತು: {code}ದ ₹{total} ನೀವು ಒಪ್ಪಿದ್ದೀರಿ. ಸೇಠ್ ಅವರು ಒಪ್ಪಿದ ಮೇಲೆ ಪಾವತಿ ಆಗುತ್ತದೆ.",
        "en": "Recorded: you approved ₹{total} for {code}. Payment follows once the jeweller approves too.",
    },
    "settlement_rejected": {
        "hi": "ठीक है, {code} का हिसाब आपने मंज़ूर नहीं किया। सेठ जी को बता दिया, वे आपसे बात करेंगे।",
        "bn": "ঠিক আছে, {code}-এর হিসাব আপনি মানেননি। শেঠজিকে জানালাম, উনি কথা বলবেন।",
        "kn": "ಸರಿ, {code} ಲೆಕ್ಕ ನೀವು ಒಪ್ಪಿಲ್ಲ. ಸೇಠ್ ಅವರಿಗೆ ತಿಳಿಸಿದ್ದೇವೆ, ಅವರು ಮಾತಾಡ್ತಾರೆ.",
        "en": "Noted: you did not approve the account for {code}. The jeweller has been told and will talk to you.",
    },
    "settlement_paid": {
        "hi": "{code} के ₹{total} का भुगतान हो गया। रेफ़रेंस {ref} (सिम्युलेटेड UPI)।",
        "bn": "{code}-এর ₹{total} দেওয়া হয়েছে। রেফারেন্স {ref} (সিমুলেটেড UPI)।",
        "kn": "{code}ದ ₹{total} ಪಾವತಿಯಾಗಿದೆ. ರೆಫರೆನ್ಸ್ {ref} (ಸಿಮ್ಯುಲೇಟೆಡ್ UPI).",
        "en": "₹{total} for {code} has been paid. Reference {ref} (simulated UPI).",
    },
    "ack_offplatform": {
        "hi": "बताने के लिए धन्यवाद। इससे यहाँ का कुछ नहीं बदलता।",
        "bn": "জানানোর জন্য ধন্যবাদ। এতে এখানকার কিছু বদলায় না।",
        "kn": "ತಿಳಿಸಿದ್ದಕ್ಕೆ ಧನ್ಯವಾದ. ಇದರಿಂದ ಇಲ್ಲಿ ಏನೂ ಬದಲಾಗಲ್ಲ.",
        "en": "Thank you for telling us. Nothing changes here.",
    },
}
JEWELLER = {
    "jeweller_confirmed": "{code}: {name} confirmed {grams} g by voice.",
    "jeweller_dispute": "{code}: {name} says {said} g was received; the ledger has {grams} g. Talk to them or ask a Café operator.",
    "jeweller_delay_days": "{code}: {name} says {days} more days are needed.",
    "jeweller_delay": "{code}: {name} says the work will be late.",
    "jeweller_progress": "{code}: progress update from {name}: “{quote}”",
    "jeweller_payment": "{code}: {name} asked about payment.",
    "jeweller_offplatform": "{name} mentioned work for another shop (recorded, nothing changed).",
    "jeweller_settlement_approved": "{code}: {name} approved the settlement of ₹{total} by voice.",
    "jeweller_settlement_rejected": "{code}: {name} did not approve the settlement (“{quote}”). Talk to them or ask a Café operator.",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _text(kind: str, lang: str, **kw) -> str:
    tpl = REPLIES[kind].get(lang) or REPLIES[kind]["en"]
    return tpl.format(**kw)


def karigar_view(session: Session, karigar_id: uuid.UUID) -> dict:
    k = session.get(Karigar, karigar_id)
    if k is None:
        raise LookupError("karigar not found")
    u = session.get(User, k.user_id) if k.user_id else None
    return {"id": str(k.id), "name": u.name if u else None, "first": ((u.name if u and u.name else "Karigar").split()[0]),
            "language": tools.karigar_language(k, u), "languages": k.languages, "skills": k.skills}


def awaiting(session: Session, karigar_id: uuid.UUID) -> Message | None:
    """The last message we sent this karigar, if it still waits for an answer."""
    last = session.scalar(select(Message).where(Message.karigar_id == karigar_id, Message.direction == "out",
                                                Message.to_party == "karigar")
                          .order_by(Message.created_at.desc()).limit(1))
    if last is None or not last.meta or not last.meta.get("await") or last.meta.get("answered"):
        return None
    if last.created_at and last.created_at < _now() - AWAIT_WINDOW:
        return None
    return last


def _shop_for(session: Session, karigar_id: uuid.UUID, waiting: Message | None) -> uuid.UUID | None:
    if waiting is not None:
        return waiting.shop_id
    return session.scalar(select(Order.shop_id).where(Order.karigar_id == karigar_id)
                          .order_by(Order.created_at.desc()).limit(1))


def _send(session: Session, *, karigar: dict, order: Order | None, shop_id, kind: str, lang: str, text: str,
          meta: dict | None = None, run_id=None) -> Message:
    m = Message(id=uuid.uuid4(), shop_id=shop_id, order_id=order.id if order else None,
                karigar_id=uuid.UUID(karigar["id"]), run_id=run_id, to_party="karigar", language=lang,
                template=kind, text=text, voice=True, status="queued", created_at=_now(), direction="out", meta=meta)
    session.add(m)
    session.flush()
    events.publish_after_commit(session, "message.queued", {
        "id": str(m.id), "shop_id": str(shop_id) if shop_id else None, "order_code": order.code if order else None,
        "to": "karigar", "language": lang, "template": kind, "text": text, "voice": True,
        "karigar_id": karigar["id"], "direction": "out", "run_id": str(run_id) if run_id else None})
    return m


def _tell_jeweller(session: Session, *, karigar: dict, order: Order | None, shop_id, kind: str, run_id=None, **kw) -> None:
    text = JEWELLER[kind].format(name=karigar["name"] or "The karigar", code=order.code if order else "", **kw)
    m = Message(id=uuid.uuid4(), shop_id=shop_id, order_id=order.id if order else None,
                karigar_id=uuid.UUID(karigar["id"]), run_id=run_id, to_party="jeweller", language="en",
                template=kind, text=text.lstrip(": "), voice=False, status="queued", created_at=_now(), direction="out")
    session.add(m)
    session.flush()
    events.publish_after_commit(session, "message.queued", {
        "id": str(m.id), "shop_id": str(shop_id) if shop_id else None, "order_code": order.code if order else None,
        "to": "jeweller", "language": "en", "template": kind, "text": m.text, "voice": False,
        "karigar_id": karigar["id"], "direction": "out"})


def _confirm(session: Session, *, entry: LedgerEntry, karigar: dict, inbound: Message, intent: dict, status: str,
             order: Order) -> Confirmation:
    c = Confirmation(id=uuid.uuid4(), ledger_entry_id=entry.id, party="karigar", channel=inbound.channel,
                     audio_path=inbound.audio_path, transcript=inbound.transcript, language=intent.get("language"),
                     intent=intent, status=status, at=_now(), message_id=inbound.id,
                     karigar_id=uuid.UUID(karigar["id"]))
    session.add(c)
    session.flush()
    events.publish_after_commit(session, "confirmation.recorded", {
        "shop_id": str(order.shop_id), "order_code": order.code, "seq": entry.seq, "kind": entry.kind,
        "status": status, "karigar_id": karigar["id"], "said_g": intent.get("weight_g")})
    return c


def ask_settlement(session: Session, *, settlement, order: Order, lang: str, run_id=None) -> Message:
    """The spoken summary (Settlement Agent, guarded) and our own yes/no question; the answer approves or rejects."""
    karigar = karigar_view(session, order.karigar_id)
    excess = next((l["mg"] for l in settlement.lines if l["code"] == "EXCESS_LOSS_FOR_DISCUSSION_MG"), 0)
    ex = _text("settlement_excess", lang, excess=f"{excess / 1000:.3f}") if excess else ""
    text = f"{settlement.karigar_summary} {_text('settlement_question', lang, excess=ex)}"
    return _send(session, karigar=karigar, order=order, shop_id=order.shop_id, kind="settlement_ask", lang=lang,
                 text=text, run_id=run_id, meta={"await": "approve_settlement", "settlement_id": str(settlement.id),
                                                 "order_code": order.code, "total": f"{settlement.total_paise / 100:.2f}"})


def tell_paid(session: Session, *, settlement, order: Order) -> Message:
    karigar = karigar_view(session, order.karigar_id)
    lang = karigar["language"] if karigar["language"] in LANGS else "en"
    return _send(session, karigar=karigar, order=order, shop_id=order.shop_id, kind="settlement_paid", lang=lang,
                 text=_text("settlement_paid", lang, code=order.code, total=f"{settlement.total_paise / 100:.2f}",
                            ref=settlement.upi_ref))


def _settlement_for(session: Session, waiting: Message | None, order: Order | None):
    from app.models import Settlement
    if waiting is not None and waiting.meta.get("settlement_id"):
        return session.get(Settlement, uuid.UUID(waiting.meta["settlement_id"]))
    if order is not None:
        return session.scalar(select(Settlement).where(Settlement.order_id == order.id,
                                                       Settlement.status == "pending_approval"))
    return None


def handle_inbound(session: Session, *, karigar_id: uuid.UUID, transcript: str, lang: str | None,
                   audio_path: str | None = None, heard_by: str = "typed", channel: str = "sim",
                   stt: dict | None = None) -> dict:
    karigar = karigar_view(session, karigar_id)
    waiting = awaiting(session, karigar_id)
    shop_id = _shop_for(session, karigar_id, waiting)
    if shop_id is None:
        raise LookupError("this karigar has no orders yet")
    wait_order = session.scalar(select(Order).where(Order.code == waiting.meta["order_code"])) if waiting else None

    inbound = Message(id=uuid.uuid4(), shop_id=shop_id, order_id=wait_order.id if wait_order else None,
                      karigar_id=karigar_id, to_party="jeweller", channel=channel, language=lang, template="voice_note",
                      text=transcript, transcript=transcript, voice=audio_path is not None, status="received",
                      created_at=_now(), direction="in", audio_path=audio_path, heard_by=heard_by,
                      meta={"answers": str(waiting.id)} if waiting else None)
    session.add(inbound)
    session.flush()
    events.publish_after_commit(session, "voice.received", {
        "shop_id": str(shop_id), "karigar_id": str(karigar_id), "message_id": str(inbound.id), "text": transcript,
        "heard_by": heard_by, "order_code": wait_order.code if wait_order else None})
    session.commit()

    # the order this note answers goes first, so a bare "haan" has exactly one place to land
    orders = vi.order_context(session, shop_id, karigar_id, wait_order.code if wait_order else None)
    if wait_order is not None and not orders:
        orders = vi.order_context(session, shop_id, karigar_id)
    asked = None
    if waiting is not None:
        asked = {"text": waiting.text, "order_code": waiting.meta.get("order_code"),
                 "asks": ("tell_weight" if waiting.meta.get("asked") == "weight" else "confirm_weight")
                 if waiting.meta["await"] == "confirm_entry" else "confirm_disputed_weight",
                 "ledger_weight_g": float(waiting.meta["grams"]) if waiting.meta.get("grams") else None,
                 "said_weight_g": waiting.meta.get("said")}
        if waiting.meta["await"] == "approve_settlement":
            asked = {"text": waiting.text, "order_code": waiting.meta.get("order_code"), "asks": "approve_settlement",
                     "total_rupees": waiting.meta.get("total")}
    understood = vi.understand(session, transcript=transcript, shop_id=shop_id, lang=lang, speaker="karigar",
                               karigar_id=karigar_id, orders=orders, trigger="voice.received", stt=stt,
                               replying_to=asked)
    it = understood["intent"]
    intent = it["intent"]
    reply_lang = it.get("language") if it.get("language") in LANGS else karigar["language"]
    if lang in LANGS:
        reply_lang = lang
    run_id = uuid.UUID(understood["run_id"])
    inbound = session.get(Message, inbound.id)
    inbound.language = reply_lang
    code = (waiting.meta.get("order_code") if waiting else None) or it.get("order_code")
    order = session.scalar(select(Order).where(Order.code == code)) if code else None
    if order is not None:
        inbound.order_id = order.id
    base = {"name": karigar["first"], "code": code or ""}
    confirmation = None
    reply_kind, reply_meta, fmt = None, None, {}

    def entry_of(o: Order) -> LedgerEntry | None:
        if waiting is not None and waiting.meta.get("entry_id"):
            return session.get(LedgerEntry, waiting.meta["entry_id"])
        return session.scalar(select(LedgerEntry).where(LedgerEntry.order_id == o.id, LedgerEntry.kind == "ISSUE")
                              .order_by(LedgerEntry.seq.desc()))

    said = it.get("weight_g")
    mode = waiting.meta.get("await") if waiting else None
    if mode == "confirm_dispute" and intent in ("confirm_weight", "dispute_weight"):
        entry = session.get(LedgerEntry, waiting.meta["entry_id"])
        yes = intent == "confirm_weight" and (said is None or abs(said - waiting.meta["said"]) < 0.0005)
        if yes and entry is not None:
            confirmation = _confirm(session, entry=entry, karigar=karigar, inbound=inbound, status="disputed",
                                    intent={**it, "weight_g": waiting.meta["said"]}, order=order)
            reply_kind, fmt = "dispute_logged", {"said": f"{waiting.meta['said']:.3f}"}
            _tell_jeweller(session, karigar=karigar, order=order, shop_id=shop_id, kind="jeweller_dispute", run_id=run_id,
                           said=f"{waiting.meta['said']:.3f}", grams=waiting.meta["grams"])
        elif said is not None and said != waiting.meta["said"]:
            reply_kind = "dispute_check"
            fmt = {"said": f"{said:.3f}", "grams": waiting.meta["grams"]}
            reply_meta = {**waiting.meta, "said": said}
        else:                                   # "no": ask for the weight again, the entry still waits
            reply_kind = "ask_weight"
            reply_meta = {"await": "confirm_entry", "entry_id": waiting.meta["entry_id"], "asked": "weight",
                          "order_code": code, "grams": waiting.meta["grams"], "kind": waiting.meta.get("kind")}
    elif intent in ("confirm_weight", "dispute_weight") and order is not None and mode != "approve_settlement":
        entry = entry_of(order)
        grams = f"{entry.gross_mg / 1000:.3f}" if entry else None
        status = tools.confirmation_status(session, entry.id) if entry else None
        differs = said is not None and entry is not None and abs(said - entry.gross_mg / 1000) >= 0.0005
        if entry is None:
            reply_kind = None
        elif differs:
            reply_kind, fmt = "dispute_check", {"said": f"{said:.3f}", "grams": grams}
            reply_meta = {"await": "confirm_dispute", "entry_id": entry.id, "order_code": order.code,
                          "grams": grams, "said": said, "kind": entry.kind}
        elif intent == "dispute_weight" or (said is None and waiting is not None
                                            and waiting.meta.get("asked") == "weight"):
            # "no", or a bare "yes" to "how many grams?": that question needs a weight, so ask again
            reply_kind, fmt = "ask_weight", {}
            reply_meta = {"await": "confirm_entry", "entry_id": entry.id, "order_code": order.code, "grams": grams,
                          "kind": entry.kind, "asked": "weight"}
        elif status == "confirmed":
            reply_kind, fmt = "already_confirmed", {"grams": grams}
        else:
            confirmation = _confirm(session, entry=entry, karigar=karigar, inbound=inbound, status="confirmed",
                                    intent=it, order=order)
            reply_kind, fmt = "confirm_receipt", {"grams": grams}
            _tell_jeweller(session, karigar=karigar, order=order, shop_id=shop_id, kind="jeweller_confirmed",
                           run_id=run_id, grams=grams)
    elif intent in ("report_delay", "report_progress") and (order is None or order.status not in ("issued", "in_progress")) \
            and len(out_ := list(session.scalars(select(Order).where(Order.karigar_id == karigar_id, Order.shop_id == shop_id,
                                                                   Order.status.in_(("issued", "in_progress")))))) == 1:
        # a delay or progress note can only be about gold still out: with exactly one order out, it is that one
        # (the M13 eval caught the model pinning "3 more days" on an order already returned)
        order = out_[0]
        code = base["code"] = order.code
        inbound.order_id = order.id
        intent_ = intent
        if intent_ == "report_delay":
            days = it.get("delay_days")
            reply_kind, fmt = ("ack_delay_days", {"days": days}) if days else ("ack_delay", {})
            _tell_jeweller(session, karigar=karigar, order=order, shop_id=shop_id, run_id=run_id,
                           kind="jeweller_delay_days" if days else "jeweller_delay", **({"days": days} if days else {}))
        else:
            reply_kind = "ack_progress"
            _tell_jeweller(session, karigar=karigar, order=order, shop_id=shop_id, kind="jeweller_progress", run_id=run_id,
                           quote=transcript[:120])
    elif intent == "report_delay":
        days = it.get("delay_days")
        reply_kind, fmt = ("ack_delay_days", {"days": days}) if days else ("ack_delay", {})
        _tell_jeweller(session, karigar=karigar, order=order, shop_id=shop_id, run_id=run_id,
                       kind="jeweller_delay_days" if days else "jeweller_delay", **({"days": days} if days else {}))
    elif intent == "report_progress":
        reply_kind = "ack_progress"
        _tell_jeweller(session, karigar=karigar, order=order, shop_id=shop_id, kind="jeweller_progress", run_id=run_id,
                       quote=transcript[:120])
    elif intent == "ask_payment":
        reply_kind = "ack_payment"
        _tell_jeweller(session, karigar=karigar, order=order, shop_id=shop_id, kind="jeweller_payment", run_id=run_id)
    elif intent in ("approve_settlement", "reject_settlement") or (
            mode == "approve_settlement" and intent in ("confirm_weight", "dispute_weight") and said is None):
        from app.domain import settlement as st
        s_ = _settlement_for(session, waiting if mode == "approve_settlement" else None, order)
        approve = intent in ("approve_settlement", "confirm_weight")
        if s_ is None or s_.status != "pending_approval":
            reply_kind = "ack_settlement"
        else:
            order = order or session.get(Order, s_.order_id)
            code = order.code
            base["code"] = code
            inbound.order_id = order.id
            try:
                st.decide(session, s_, party="karigar", decision="approve" if approve else "reject", channel=inbound.channel,
                          evidence={"message_id": str(inbound.id), "transcript": transcript, "audio_path": audio_path,
                                    "run_id": str(run_id), "heard_by": heard_by})
            except st.Blocked:
                pass
            total = f"{s_.total_paise / 100:.2f}"
            reply_kind, fmt = ("settlement_approved" if approve else "settlement_rejected"), {"total": total}
            reply_meta = None
            _tell_jeweller(session, karigar=karigar, order=order, shop_id=shop_id, run_id=run_id,
                           kind="jeweller_settlement_approved" if approve else "jeweller_settlement_rejected",
                           total=total, quote=transcript[:120])
    elif intent == "declare_offplatform_work":
        reply_kind = "ack_offplatform"
        _tell_jeweller(session, karigar=karigar, order=order, shop_id=shop_id, kind="jeweller_offplatform", run_id=run_id)

    if reply_kind is None:                       # not understood: the agent's own "say it again?" in their language
        text = it.get("reply_text") or _text("ask_weight", reply_lang, **base)
        reply = _send(session, karigar=karigar, order=order, shop_id=shop_id, kind="clarify", lang=reply_lang,
                      text=text, meta=dict(waiting.meta) if waiting else None, run_id=run_id)
    else:
        reply = _send(session, karigar=karigar, order=order, shop_id=shop_id, kind=reply_kind, lang=reply_lang,
                      text=_text(reply_kind, reply_lang, **{**base, **fmt}), meta=reply_meta, run_id=run_id)
    if waiting is not None and (reply_meta is not None or reply_kind in ("confirm_receipt", "dispute_logged",
                                                                         "already_confirmed", "settlement_approved",
                                                                         "settlement_rejected")):
        waiting = session.get(Message, waiting.id)
        waiting.meta = {**waiting.meta, "answered": str(inbound.id)}
    inbound.status = "answered"
    session.commit()
    oc = order.code if order else None
    return {"inbound": message_out(session.get(Message, inbound.id), oc), "reply": message_out(reply, oc),
            "intent": it, "mode": understood["mode"], "run_id": understood["run_id"],
            "confirmation": None if confirmation is None else {
                "id": str(confirmation.id), "status": confirmation.status, "order_code": order.code if order else None,
                "entry_seq": session.get(LedgerEntry, confirmation.ledger_entry_id).seq},
            "candidates": understood["candidates"], "guard": understood["guard"]}


def message_out(m: Message, code: str | None = None) -> dict:
    return {"id": str(m.id), "direction": m.direction or "out", "to": m.to_party, "template": m.template,
            "text": m.text, "transcript": m.transcript, "language": m.language, "voice": bool(m.voice),
            "heard_by": m.heard_by, "status": m.status, "order_code": code,
            "has_audio": bool(m.audio_path) if m.direction == "in" else bool(m.voice),
            "awaits": (m.meta or {}).get("await") if not (m.meta or {}).get("answered") else None,
            "created_at": m.created_at.isoformat() if m.created_at else None,
            "delivered_at": m.delivered_at.isoformat() if m.delivered_at else None}
