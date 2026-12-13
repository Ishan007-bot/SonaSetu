"""Rule-based answers used when Lyzr cannot answer (build.md 7.5). Plain, predictable, always available.

Voice intent: keyword lists per language + the number normaliser. The reply repeats what was understood and
ends with a yes/no question, like the agent's, so the karigar's experience does not change.
"""
from __future__ import annotations

import re
import unicodedata

KEYWORDS: dict[str, list[str]] = {
    "dispute_weight": ["nahi", "nahin", "nai", "galat", "kam", "zyada", "jyada", "wrong", "less", "not correct",
                       "नहीं", "नही", "गलत", "ग़लत", "कम", "ज्यादा", "ज़्यादा", "না", "ভুল", "কম", "বেশি",
                       "ইল্লা", "ಇಲ್ಲ", "ತಪ್ಪು", "ಕಡಿಮೆ", "ಜಾಸ್ತಿ", "illa", "tappu", "kadime", "bhul", "kom"],
    "report_delay": ["der", "deri", "late", "delay", "देर", "দেরি", "ತಡ", "tada", "dheere"],
    # weak: only a delay when a number of days is also spoken ("3 din aur lagega")
    "report_delay_weak": ["lagega", "lagenge", "aur", "और", "लगेगा", "लगेंगे", "লাগবে", "আরও", "আরো", "ಇನ್ನೂ",
                          "ಬೇಕು", "lagbe", "more", "days"],
    "report_progress": ["ho gaya", "ban gaya", "tayyar", "taiyar", "ready", "ban raha", "chal raha", "finished",
                        "हो गया", "बन गया", "तैयार", "चल रहा", "बन रहा", "হয়ে গেছে", "তৈরি", "বানাচ্ছি",
                        "হয়ে যাবে", "শেষ", "প্রায়", "ಆಯಿತು", "ಮುಗಿದಿದೆ", "ರೆಡಿ", "ಮಾಡುತ್ತಿದ್ದೇನೆ", "hoye geche", "toiri", "shesh", "mugidide", "aaytu", "mugitu", "aadha", "adha", "half", "आधा", "आधे", "অর্ধেক", "ardhek", "ಅರ್ಧ", "ardha", "polish", "पॉलिश", "পালিশ", "ಪಾಲಿಶ್", "finishing", "फिनिशिंग"],
    "ask_payment": ["paisa", "paise", "payment", "majduri", "mazdoori", "rupaye", "rupees", "pay", "पैसा", "पैसे",
                    "भुगतान", "मजदूरी", "मज़दूरी", "টাকা", "পয়সা", "মজুরি", "পেমেন্ট", "ಹಣ", "ದುಡ್ಡು", "ಕೂಲಿ",
                    "ಸಂಬಳ", "ಪೇಮೆಂಟ್", "taka", "duddu", "kooli", "hana", "mojuri", "mojurir", "sambala", "पेमेंट", "पगार", "pagar", "रुपये", "रुपया", "salary", "money", "ಪಗಾರ", "ಹಣ", "বেতন", "পারিশ্রমিক"],
    "approve_settlement": ["manjoor", "manzoor", "approve", "sweekar", "मंजूर", "मंज़ूर", "स्वीकार", "মঞ্জুর",
                           "রাজি", "ಒಪ್ಪಿಗೆ", "ಒಪ್ಪುತ್ತೇನೆ", "agree", "accept", "राज़ी", "राजी", "मानता हूँ", "ಒಪ್ಪುತ್ತೀನಿ", "ಒಪ್ಪಿದ್ದೇನೆ", "mane nilam", "মেনে নিলাম", "মানছি"],
    "reject_settlement": ["namanjoor", "reject", "नामंजूर", "अस्वीकार", "রাজি না", "ಒಪ್ಪಲ್ಲ", "ಒಪ್ಪುವುದಿಲ್ಲ", "नहीं मानता", "नहीं मानूंगा", "nahi manta", "মানি না", "মানছি না", "ಒಪ್ಪೋದಿಲ್ಲ", "disagree"],
    "declare_offplatform_work": ["dusri dukan", "dusre seth", "bahar ka kaam", "दूसरी दुकान", "दूसरे सेठ",
                                 "অন্য দোকান", "ಬೇರೆ ಅಂಗಡಿ", "dusre ka kaam", "dusri jagah", "दूसरे दुकान", "दूसरी जगह", "दूसरे जौहरी", "बाहर का काम", "another shop", "other shop", "another jeweller", "অন্য মহাজন", "অন্য জায়গায়", "বাইরের কাজ", "anya dokan", "ಬೇರೆ ಕಡೆ", "ಬೇರೆ ಸೇಠ್", "bere angadi", "bere kade"],
    "confirm_weight": ["haan", "han", "haa", "ha ji", "sahi", "theek", "thik", "ok", "okay", "yes", "correct",
                       "barabar", "mil gaya", "mila", "हाँ", "हां", "सही", "ठीक", "बराबर", "मिल गया", "मिला",
                       "হ্যাঁ", "হ্যা", "হাঁ", "ঠিক", "সঠিক", "পেয়েছি", "পেয়েছি", "ಹೌದು", "ಸರಿ",
                       "ಸರಿಯಾಗಿದೆ", "ಬಂತು", "ಸಿಕ್ಕಿದೆ", "houdu", "sari", "hyan", "thik ache"],
}

# the final account (M11). "hisab theek hai" approves the account; it is not a weight confirmation
SETTLEMENT_WORDS = ["hisab", "hisaab", "hishab", "hisheb", "lekka", "lekkha", "settlement", "account", "हिसाब",
                    "হিসাব", "হিসেব", "ಲೆಕ್ಕ", "ಲೆಕ್ಕಾಚಾರ"]

REPLIES = {
    "confirm": {"hi": "{code}, {w} ग्राम, सही है?", "bn": "{code}, {w} গ্রাম, ঠিক আছে?",
                "kn": "{code}, {w} ಗ್ರಾಂ, ಸರಿನಾ?", "ta": "{code}, {w} கிராம், சரியா?", "en": "{code}, {w} grams, correct?"},
    "confirm_nowt": {"hi": "{code} का वज़न सही है, ठीक है?", "bn": "{code}-এর ওজন ঠিক আছে, তাই তো?",
                     "kn": "{code} ತೂಕ ಸರಿ ಇದೆ, ಅಲ್ವಾ?", "ta": "{code} எடை சரி, இல்லையா?",
                     "en": "{code} weight is correct, yes?"},
    "dispute": {"hi": "{code} का वज़न आपके हिसाब से {w} ग्राम है, सही है?",
                "bn": "{code}-এর ওজন আপনার হিসাবে {w} গ্রাম, ঠিক আছে?",
                "kn": "{code} ತೂಕ ನಿಮ್ಮ ಪ್ರಕಾರ {w} ಗ್ರಾಂ, ಸರಿನಾ?", "ta": "{code} எடை உங்கள் கணக்கில் {w} கிராம், சரியா?",
                "en": "You say {code} weighs {w} grams, correct?"},
    "dispute_nowt": {"hi": "{code} का वज़न आपके हिसाब से गलत है, सही समझा?",
                     "bn": "{code}-এর ওজন আপনার মতে ভুল, ঠিক বুঝেছি?", "kn": "{code} ತೂಕ ತಪ್ಪು ಅಂತೀರಾ, ಸರಿನಾ?",
                     "ta": "{code} எடை தவறு என்கிறீர்கள், சரியா?", "en": "You say the {code} weight is wrong, right?"},
    "delay": {"hi": "{code} में {d} दिन और लगेंगे, सही है?", "bn": "{code}-এ আরও {d} দিন লাগবে, ঠিক আছে?",
              "kn": "{code}ಗೆ ಇನ್ನೂ {d} ದಿನ ಬೇಕು, ಸರಿನಾ?", "ta": "{code}க்கு இன்னும் {d} நாள் ஆகும், சரியா?",
              "en": "{code} needs {d} more days, correct?"},
    "delay_nod": {"hi": "{code} में देर होगी, सही है?", "bn": "{code}-এ দেরি হবে, ঠিক আছে?",
                  "kn": "{code} ತಡ ಆಗುತ್ತೆ, ಸರಿನಾ?", "ta": "{code} தாமதமாகும், சரியா?", "en": "{code} will be late, correct?"},
    "progress": {"hi": "{code} का काम चल रहा है, सही है?", "bn": "{code}-এর কাজ চলছে, ঠিক আছে?",
                 "kn": "{code} ಕೆಲಸ ನಡೀತಿದೆ, ಸರಿನಾ?", "ta": "{code} வேலை நடக்கிறது, சரியா?",
                 "en": "{code} work is in progress, correct?"},
    "payment": {"hi": "आप {code} की मजदूरी के बारे में पूछ रहे हैं, सही है?",
                "bn": "আপনি {code}-এর মজুরির কথা জিজ্ঞেস করছেন, ঠিক আছে?",
                "kn": "{code} ಕೂಲಿ ಬಗ್ಗೆ ಕೇಳ್ತಿದ್ದೀರಾ, ಸರಿನಾ?", "ta": "{code} கூலி பற்றி கேட்கிறீர்கள், சரியா?",
                "en": "You are asking about payment for {code}, right?"},
    "approve": {"hi": "आप {code} का हिसाब मंजूर कर रहे हैं, सही है?", "bn": "আপনি {code}-এর হিসাব মেনে নিচ্ছেন, ঠিক আছে?",
                "kn": "{code} ಲೆಕ್ಕ ಒಪ್ಪುತ್ತೀರಾ, ಸರಿನಾ?", "ta": "{code} கணக்கை ஏற்கிறீர்கள், சரியா?",
                "en": "You approve the {code} settlement, right?"},
    "reject": {"hi": "आप {code} का हिसाब नहीं मान रहे, सही है?", "bn": "আপনি {code}-এর হিসাব মানছেন না, ঠিক আছে?",
               "kn": "{code} ಲೆಕ್ಕ ಒಪ್ಪಲ್ಲ ಅಂತೀರಾ, ಸರಿನಾ?", "ta": "{code} கணக்கை ஏற்கவில்லை, சரியா?",
               "en": "You do not accept the {code} settlement, right?"},
    "offplatform": {"hi": "आपने दूसरा काम भी बताया, सही है?", "bn": "আপনি অন্য কাজের কথা বললেন, ঠিক আছে?",
                    "kn": "ಬೇರೆ ಕೆಲಸದ ಬಗ್ಗೆ ಹೇಳಿದ್ರಿ, ಸರಿನಾ?", "ta": "வேறு வேலை பற்றி சொன்னீர்கள், சரியா?",
                    "en": "You mentioned other work, right?"},
    "other": {"hi": "माफ़ कीजिए, समझ नहीं आया। फिर से बोलेंगे?", "bn": "দুঃখিত, বুঝতে পারিনি। আবার বলবেন?",
              "kn": "ಕ್ಷಮಿಸಿ, ಅರ್ಥ ಆಗಲಿಲ್ಲ. ಮತ್ತೆ ಹೇಳ್ತೀರಾ?", "ta": "மன்னிக்கவும், புரியவில்லை. மீண்டும் சொல்வீர்களா?",
              "en": "Sorry, I did not get that. Could you say it again?"},
}


def _norm(s: str) -> str:
    return unicodedata.normalize("NFC", s).lower().replace("़", "").replace("়", "")


_SPLIT = re.compile(r"[\s,.!?।॥;:\"'()\[\]\-–—/]+")


def _tokens(text: str) -> list[str]:
    return [t for t in _SPLIT.split(_norm(text)) if t]


def _has(text: str, words: list[str]) -> bool:
    """Whole-word match (so সোনা, gold, never matches না, no). Indic words may carry a suffix
    (মজুরির = of wages), so a native-script word of 3+ characters also matches as a word prefix."""
    toks = _tokens(text)
    for w in words:
        parts = _tokens(w)
        if not parts:
            continue
        n = len(parts)
        for i in range(len(toks) - n + 1):
            window = toks[i:i + n]
            if window[:-1] != parts[:-1]:
                continue
            last, want = window[-1], parts[-1]
            if last == want or (not want.isascii() and len(want) >= 3 and last.startswith(want)):
                return True
    return False


YES_WORDS = ["haan", "han", "haa", "ha", "ji", "yes", "ok", "okay", "theek", "thik", "sahi", "हाँ", "हां", "जी", "ठीक",
             "सही", "হ্যাঁ", "হ্যা", "হাঁ", "ঠিক", "আছে", "ಹೌದು", "ಸರಿ", "ಇದೆ", "houdu", "sari", "ache", "hai", "है",
             "bilkul", "बिलकुल", "একদম", "dada", "দাদা", "bhaiya", "भैया", "seth", "सेठ"]


def is_bare_yes(text: str) -> bool:
    """Only yes-words (and polite fillers), no no-word and no number: 'haan', 'হ্যাঁ দাদা', 'ಹೌದು ಸರಿ ಇದೆ'."""
    toks = _tokens(text)
    if not toks or _has(text, KEYWORDS["dispute_weight"]) or any(ch.isdigit() for ch in text):
        return False
    yes = {_tokens(w)[0] for w in YES_WORDS if _tokens(w)}
    return all(t in yes for t in toks) and any(t in yes - {"ji", "जी", "আছে", "ಇದೆ", "hai", "है", "dada", "দাদা",
                                                            "bhaiya", "भैया", "seth", "सेठ"} for t in toks)


NO_WORDS = ["na", "nahi", "nahin", "no", "nope", "ना", "नहीं", "नही", "না", "নাহ", "ಇಲ್ಲ", "illa", "beda", "ಬೇಡ",
            "ji", "जी", "dada", "দাদা", "bhaiya", "भैया", "seth", "सेठ"]


def is_bare_no(text: str) -> bool:
    """Only no-words (and polite fillers), no number: 'না', 'nahi ji', 'ಇಲ್ಲ'."""
    toks = _tokens(text)
    if not toks or any(ch.isdigit() for ch in text):
        return False
    no = {_tokens(w)[0] for w in NO_WORDS if _tokens(w)}
    fill = {_tokens(w)[0] for w in ["ji", "जी", "dada", "দাদা", "bhaiya", "भैया", "seth", "सेठ"]}
    return all(t in no for t in toks) and any(t not in fill for t in toks)


def reply(kind: str, lang: str, **kw) -> str:
    tpl = REPLIES[kind].get(lang) or REPLIES[kind]["en"]
    kw.setdefault("code", "")
    return " ".join(tpl.format(**kw).split()).lstrip(", ").replace(" ,", ",")


def voice_intent(message: dict) -> dict:
    """Same input and output as the Voice Intent Agent (build.md 7.4)."""
    text = message.get("transcript", "")
    lang = message.get("language_hint") or "hi"
    orders = message.get("CONTEXT", {}).get("open_orders", [])
    cands = message.get("NUMBER_CANDIDATES", [])
    days = message.get("DELAY_DAYS")

    code = next((o["code"] for o in orders if o["code"] and (o["code"].lower() in text.lower()
                                                            or o["code"].split("-")[-1] in text)), None)
    if code is None and len(orders) == 1:
        code = orders[0]["code"]
    expected = next((o.get("expected_weight_g") for o in orders if o["code"] == code), None)

    weight = None
    if cands:
        grams = [c for c in cands if c.get("unit") in ("g", "mg")] or cands
        weight = (min(grams, key=lambda c: abs(c["grams"] - expected)) if expected is not None else grams[0])["grams"]

    dispute = _has(text, KEYWORDS["dispute_weight"])
    confirm = _has(text, KEYWORDS["confirm_weight"])
    asked = message.get("REPLYING_TO") or {}
    if asked.get("asks") == "confirm_weight" and is_bare_yes(text):
        code = code or asked.get("order_code")
        confirm = True                                   # "হ্যাঁ" to "did you get 18.235 g?" is a yes to that weight
    if weight is not None and expected is not None and abs(weight - expected) > 0.0015:
        intent = "dispute_weight"
    elif _has(text, KEYWORDS["reject_settlement"]):
        intent = "reject_settlement"
    elif weight is None and _has(text, SETTLEMENT_WORDS) and dispute:
        intent = "reject_settlement"                     # "hisab galat hai", "মজুরি কম ধরা হয়েছে"
    elif _has(text, KEYWORDS["approve_settlement"]):
        intent = "approve_settlement"
    elif weight is None and _has(text, SETTLEMENT_WORDS) and confirm:
        intent = "approve_settlement"                    # "hisab theek hai", "ಲೆಕ್ಕ ಸರಿ ಇದೆ"
    elif _has(text, KEYWORDS["ask_payment"]):
        intent = "ask_payment"
    elif weight is None and (_has(text, KEYWORDS["report_delay"])
                             or (days is not None and _has(text, KEYWORDS["report_delay_weak"]))):
        intent = "report_delay"
    elif weight is not None:
        intent = "dispute_weight" if dispute else "confirm_weight"      # "sahi nahi hai": the no wins
    elif _has(text, KEYWORDS["declare_offplatform_work"]):
        intent = "declare_offplatform_work"
    elif _has(text, KEYWORDS["report_progress"]):
        intent = "report_progress"
    elif dispute:
        intent = "dispute_weight"
    elif confirm:
        intent = "confirm_weight"
    else:
        intent = "other"

    w = f"{weight:.3f}" if weight is not None else None
    kind = {
        "confirm_weight": "confirm" if w else "confirm_nowt", "dispute_weight": "dispute" if w else "dispute_nowt",
        "report_delay": "delay" if days is not None else "delay_nod", "report_progress": "progress",
        "ask_payment": "payment", "approve_settlement": "approve", "reject_settlement": "reject",
        "declare_offplatform_work": "offplatform", "other": "other",
    }[intent]
    signals = sum([weight is not None, code is not None, intent != "other"])
    return {
        "intent": intent, "order_code": code,
        "weight_g": weight if intent in ("confirm_weight", "dispute_weight") else None,
        "delay_days": days if intent == "report_delay" else None,
        "language": lang if lang in ("hi", "bn", "kn", "ta", "en") else "hi",
        "confidence": round(0.3 + 0.15 * signals, 2),
        "reply_text": reply(kind, lang, code=code or "", w=w or "", d=days if days is not None else ""),
    }
