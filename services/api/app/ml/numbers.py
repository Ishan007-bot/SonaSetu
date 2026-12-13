"""Number normaliser for spoken weights (build.md 6.4).

Speech-to-text gives back text such as "unnees point nau sau saat gram", "উনিশ দশমিক নয়শো সাত",
"ಹತ್ತೊಂಬತ್ತು ಪಾಯಿಂಟ್ ಒಂಬತ್ತು ಸೊನ್ನೆ ಏಳು" or simply "19.907 ग्राम". This module finds every number in it
and returns candidates in grams. The Voice Intent Agent may only choose among these candidates; it never
writes a number itself.

Covers Hindi, Bengali and Kannada (native script and common romanised spellings), English words and
digits in any of the four scripts. Decimal parts may be spoken digit by digit ("nau shunya saat") or as one
number ("nau sau saat"); both give .907. "19 gram 907 milligram" also gives 19.907.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal

# ---------------------------------------------------------------- word lists (value -> spellings)

HI_SCRIPT = (
    "शून्य एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस "
    "बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस "
    "पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस "
    "सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन अट्ठावन उनसठ साठ "
    "इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर "
    "पचहत्तर छिहत्तर सतहत्तर अठहत्तर उन्यासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी "
    "सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे पचानवे छियानवे सत्तानवे अट्ठानवे "
    "निन्यानवे"
).split()
HI_SCRIPT_EXTRA = {"छः": 6, "छे": 6, "छै": 6, "पांच": 5, "ज़ीरो": 0, "जीरो": 0, "सिफ़र": 0, "सिफर": 0,
                   "पन्द्रह": 15, "अठ्ठाईस": 28, "उन्तीस": 29, "चव्वालीस": 44, "पैंतिस": 35, "सत्रा": 17}

HI_ROMAN = (
    "shunya ek do teen char paanch chhah saat aath nau das gyarah barah terah chaudah pandrah solah satrah "
    "atharah unnees bees ikkees baees teis chaubees pachchees chhabbees sattaees atthaees untees tees "
    "iktees battees taintees chauntees paintees chhattees saintees adtees untaalees chaalees iktaalees "
    "bayaalees taintaalees chavaalees paintaalees chhiyaalees saintaalees adtaalees unchaas pachaas "
    "ikyaavan baavan tirpan chauvan pachpan chhappan sattaavan atthaavan unsath saath iksath baasath "
    "tirsath chaunsath painsath chhiyaasath sadsath adsath unhattar sattar ikhattar bahattar tihattar "
    "chauhattar pachhattar chhihattar satattar athattar unyaasi assi ikyaasi bayaasi tiraasi chauraasi "
    "pachaasi chhiyaasi sattaasi athaasi navaasi nabbe ikyaanve baanve tiraanve chauraanve pachaanve "
    "chhiyaanve sattaanve atthaanve ninyaanve"
).split()
HI_ROMAN_EXTRA = {"chhe": 6, "che": 6, "chah": 6, "chhah": 6, "panch": 5, "pach": 5, "gyara": 11, "bara": 12,
                  "tera": 13, "chauda": 14, "pandra": 15, "sola": 16, "satra": 17, "athara": 18, "unis": 19,
                  "unnis": 19, "bis": 20, "ikkis": 21, "bais": 22, "teis": 23, "tes": 30, "adtis": 38,
                  "pachas": 50, "sath": 60, "sattar": 70, "assi": 80, "nabbe": 90, "naw": 9, "nav": 9,
                  "athais": 28, "attais": 28, "satais": 27, "pachis": 25, "chabis": 26, "chaubis": 24,
                  "battis": 32, "chhattis": 36, "chalis": 40, "sifar": 0}

BN_SCRIPT = (
    "শূন্য এক দুই তিন চার পাঁচ ছয় সাত আট নয় দশ এগারো বারো তেরো চোদ্দ পনেরো ষোলো সতেরো আঠারো উনিশ "
    "কুড়ি একুশ বাইশ তেইশ চব্বিশ পঁচিশ ছাব্বিশ সাতাশ আঠাশ ঊনত্রিশ তিরিশ একত্রিশ বত্রিশ তেত্রিশ "
    "চৌত্রিশ পঁয়ত্রিশ ছত্রিশ সাঁইত্রিশ আটত্রিশ ঊনচল্লিশ চল্লিশ একচল্লিশ বিয়াল্লিশ তেতাল্লিশ চুয়াল্লিশ "
    "পঁয়তাল্লিশ ছেচল্লিশ সাতচল্লিশ আটচল্লিশ ঊনপঞ্চাশ পঞ্চাশ একান্ন বাহান্ন তিপ্পান্ন চুয়ান্ন পঞ্চান্ন "
    "ছাপ্পান্ন সাতান্ন আটান্ন ঊনষাট ষাট একষট্টি বাষট্টি তেষট্টি চৌষট্টি পঁয়ষট্টি ছেষট্টি সাতষট্টি "
    "আটষট্টি ঊনসত্তর সত্তর একাত্তর বাহাত্তর তিয়াত্তর চুয়াত্তর পঁচাত্তর ছিয়াত্তর সাতাত্তর আটাত্তর "
    "ঊনআশি আশি একাশি বিরাশি তিরাশি চুরাশি পঁচাশি ছিয়াশি সাতাশি আটাশি ঊননব্বই নব্বই একানব্বই "
    "বিরানব্বই তিরানব্বই চুরানব্বই পঁচানব্বই ছিয়ানব্বই সাতানব্বই আটানব্বই নিরানব্বই"
).split()
BN_SCRIPT_EXTRA = {"বিশ": 20, "ত্রিশ": 30, "চৌদ্দ": 14, "ষোল": 16, "এগার": 11, "বার": 12, "তের": 13,
                   "পনের": 15, "সতের": 17, "আঠার": 18, "জিরো": 0, "ছ": 6, "ন": 9, "উনিশ": 19,
                   "উনত্রিশ": 29, "উনচল্লিশ": 39, "উনপঞ্চাশ": 49}
# Bengali fuses the hundreds: নয়শো (900), সাতশো (700), ন'শো, একশ ...
BN_HUNDRED_SUFFIXES = ("শো", "শ", "শত")
BN_HUNDRED_HEADS = {"এক": 1, "দু": 2, "দুই": 2, "তিন": 3, "চার": 4, "পাঁচ": 5, "ছ": 6, "ছয়": 6, "সাত": 7,
                    "আট": 8, "ন": 9, "নয়": 9, "নব": 9}

BN_ROMAN = {"shunyo": 0, "ek": 1, "dui": 2, "tin": 3, "char": 4, "panch": 5, "chhoy": 6, "choy": 6,
            "saat": 7, "aat": 8, "noy": 9, "nou": 9, "dosh": 10, "egaro": 11, "baro": 12, "tero": 13,
            "choddo": 14, "ponero": 15, "sholo": 16, "sotero": 17, "atharo": 18, "unish": 19, "kuri": 20,
            "bish": 20, "ekush": 21, "baish": 22, "teish": 23, "chobbish": 24, "pochish": 25,
            "chhabbish": 26, "satash": 27, "athash": 28, "untrish": 29, "tirish": 30, "trish": 30,
            "chollish": 40, "ponchash": 50, "shaat": 60, "shottor": 70, "ashi": 80, "nobboi": 90}
BN_ROMAN_HUNDREDS = {"eksho": 100, "dusho": 200, "tinsho": 300, "charsho": 400, "panchsho": 500,
                     "chhosho": 600, "satsho": 700, "atsho": 800, "nosho": 900, "noysho": 900}

KN_UNITS_SCRIPT = ["ಸೊನ್ನೆ", "ಒಂದು", "ಎರಡು", "ಮೂರು", "ನಾಲ್ಕು", "ಐದು", "ಆರು", "ಏಳು", "ಎಂಟು", "ಒಂಬತ್ತು"]
KN_TEENS_SCRIPT = ["ಹತ್ತು", "ಹನ್ನೊಂದು", "ಹನ್ನೆರಡು", "ಹದಿಮೂರು", "ಹದಿನಾಲ್ಕು", "ಹದಿನೈದು", "ಹದಿನಾರು",
                   "ಹದಿನೇಳು", "ಹದಿನೆಂಟು", "ಹತ್ತೊಂಬತ್ತು"]
KN_TENS_SCRIPT = {20: "ಇಪ್ಪತ್ತು", 30: "ಮೂವತ್ತು", 40: "ನಲವತ್ತು", 50: "ಐವತ್ತು", 60: "ಅರವತ್ತು",
                  70: "ಎಪ್ಪತ್ತು", 80: "ಎಂಬತ್ತು", 90: "ತೊಂಬತ್ತು"}
KN_HUNDREDS_SCRIPT = {100: "ನೂರು", 200: "ಇನ್ನೂರು", 300: "ಮುನ್ನೂರು", 400: "ನಾನೂರು", 500: "ಐನೂರು",
                      600: "ಆರುನೂರು", 700: "ಏಳುನೂರು", 800: "ಎಂಟುನೂರು", 900: "ಒಂಬೈನೂರು"}
KN_SCRIPT_EXTRA = {"ಸೊನ್ನೆ": 0, "ಶೂನ್ಯ": 0, "ಜೀರೋ": 0, "ನಾನ್ನೂರು": 400, "ಒಂಬತ್ತುನೂರು": 900, "ಒಂಭತ್ತು": 9,
                   "ಹತ್ತೊಂಭತ್ತು": 19, "ಆರ್ನೂರು": 600, "ಏಳ್ನೂರು": 700, "ಎಂಟ್ನೂರು": 800}
# independent vowel -> vowel sign, for fused tens + unit (ಇಪ್ಪತ್ತ + ೊಂದು = ಇಪ್ಪತ್ತೊಂದು)
KN_VOWEL_SIGN = {"ಅ": "", "ಆ": "ಾ", "ಇ": "ಿ", "ಈ": "ೀ", "ಉ": "ು", "ಊ": "ೂ", "ಎ": "ೆ", "ಏ": "ೇ", "ಐ": "ೈ",
                 "ಒ": "ೊ", "ಓ": "ೋ", "ಔ": "ೌ"}

KN_ROMAN_UNITS = ["sonne", "ondu", "eradu", "mooru", "naalku", "aidu", "aaru", "elu", "entu", "ombattu"]
KN_ROMAN_TEENS = ["hattu", "hannondu", "hanneradu", "hadimooru", "hadinaalku", "hadinaidu", "hadinaaru",
                  "hadinelu", "hadinentu", "hattombattu"]
KN_ROMAN_TENS = {20: "ippattu", 30: "moovattu", 40: "nalavattu", 50: "aivattu", 60: "aravattu",
                 70: "eppattu", 80: "embattu", 90: "tombattu"}
KN_ROMAN_HUNDREDS = {100: "nooru", 200: "innooru", 300: "munnooru", 400: "naanooru", 500: "ainooru",
                     600: "aarunooru", 700: "elunooru", 800: "entunooru", 900: "ombainooru"}

EN_UNITS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
            "sixteen seventeen eighteen nineteen").split()
EN_TENS = {20: "twenty", 30: "thirty", 40: "forty", 50: "fifty", 60: "sixty", 70: "seventy", 80: "eighty",
           90: "ninety"}

HUNDRED_WORDS = {"सौ", "सो", "শো", "শত", "ನೂರು", "hundred", "sau", "so", "sho", "shoto", "nooru", "nuru"}
THOUSAND_WORDS = {"हज़ार", "हजार", "হাজার", "ಸಾವಿರ", "thousand", "hazaar", "hazar", "hajar", "haajar",
                  "saavira", "savira"}
POINT_WORDS = {"point", "poin", "pt", "dashamlav", "dashmalav", "doshomik", "doshmik", "dashamansha",
               "पॉइंट", "पॉईंट", "प्वाइंट", "पॉइन्ट", "दशमलव", "পয়েন্ট", "পয়েন্ট", "দশমিক",
               "ಪಾಯಿಂಟ್", "ಪಾಯಿಂಟು", "ದಶಮಾಂಶ", "ಬಿಂದು", "."}
GRAM_WORDS = {"g", "gm", "gms", "gram", "grams", "gramme", "graam", "ग्राम", "গ্রাম", "ಗ್ರಾಂ", "ಗ್ರಾಮ್",
              "ಗ್ರಾಮು", "grm"}
MILLIGRAM_WORDS = {"mg", "milligram", "milligrams", "mili", "milli", "मिलीग्राम", "मिलिग्राम", "মিলিগ্রাম",
                   "ಮಿಲಿಗ್ರಾಂ", "ಮಿಲಿಗ್ರಾಮ್"}
DAY_WORDS = {"din", "dino", "dina", "dinda", "दिन", "দিন", "ದಿನ", "ದಿನಗಳು", "day", "days", "ದಿವಸ", "দিনের"}
# words that may sit inside a number phrase without ending it ("ek sau aur saat")
GLUE_WORDS = {"aur", "और", "and", "o", "ও", "mattu", "ಮತ್ತು"}

DIGIT_MAP = {ord(c): str(i) for block in ("०१२३४५६७८९", "০১২৩৪৫৬৭৮৯", "೦೧೨೩೪೫೬೭೮೯", "௦௧௨௩௪௫௬௭௮௯")
             for i, c in enumerate(block)}

# ---------------------------------------------------------------- normalisation


def _norm_script(s: str) -> str:
    """Spelling noise that speech-to-text varies on: nukta, chandrabindu, zero-width joiners."""
    s = unicodedata.normalize("NFC", s)
    for ch in ("़", "়", "಼", "‌", "‍", "'", "’"):
        s = s.replace(ch, "")
    return s.replace("ँ", "ं").replace("ঁ", "")


def _roman_key(s: str) -> str:
    """Loose key for romanised words: 'unnees', 'unnis' and 'unees' meet at the same key."""
    s = s.lower()
    s = s.replace("ee", "i").replace("oo", "u").replace("aa", "a").replace("w", "v").replace("z", "j")
    s = s.replace("ph", "f").replace("sh", "s").replace("chh", "ch")
    s = re.sub(r"(.)\1+", r"\1", s)       # collapse doubled letters
    return s


def _build_tables() -> tuple[dict[str, tuple[str, int]], dict[str, dict[str, int]]]:
    script: dict[str, tuple[str, int]] = {}
    roman: dict[str, dict[str, int]] = {"hi": {}, "bn": {}, "kn": {}, "en": {}}

    def put(word: str, lang: str, value: int) -> None:
        script.setdefault(_norm_script(word), (lang, value))

    for v, w in enumerate(HI_SCRIPT):
        put(w, "hi", v)
    for w, v in HI_SCRIPT_EXTRA.items():
        put(w, "hi", v)
    for v, w in enumerate(BN_SCRIPT):
        put(w, "bn", v)
    for w, v in BN_SCRIPT_EXTRA.items():
        put(w, "bn", v)

    for v, w in enumerate(KN_UNITS_SCRIPT):
        put(w, "kn", v)
    for i, w in enumerate(KN_TEENS_SCRIPT):
        put(w, "kn", 10 + i)
    for tens, w in KN_TENS_SCRIPT.items():
        put(w, "kn", tens)
        stem_v, stem_c = w[:-1], w[:-2]          # "ಇಪ್ಪತ್ತ" before a vowel, "ಇಪ್ಪತ್" before a consonant
        for u in range(1, 10):
            unit = KN_UNITS_SCRIPT[u]
            first = unit[0]
            if first in KN_VOWEL_SIGN:
                put(stem_v + KN_VOWEL_SIGN[first] + unit[1:], "kn", tens + u)
            else:
                put(stem_c + unit, "kn", tens + u)
                put(stem_v + "್" + unit, "kn", tens + u)
    for h, w in KN_HUNDREDS_SCRIPT.items():
        put(w, "kn", h)
    for w, v in KN_SCRIPT_EXTRA.items():
        put(w, "kn", v)

    for v, w in enumerate(HI_ROMAN):
        roman["hi"].setdefault(_roman_key(w), v)
    for w, v in HI_ROMAN_EXTRA.items():
        roman["hi"].setdefault(_roman_key(w), v)
    for w, v in {**BN_ROMAN, **BN_ROMAN_HUNDREDS}.items():
        roman["bn"].setdefault(_roman_key(w), v)
    for v, w in enumerate(KN_ROMAN_UNITS):
        roman["kn"].setdefault(_roman_key(w), v)
    for i, w in enumerate(KN_ROMAN_TEENS):
        roman["kn"].setdefault(_roman_key(w), 10 + i)
    for tens, w in KN_ROMAN_TENS.items():
        roman["kn"].setdefault(_roman_key(w), tens)
        stem = w[:-1]                               # "ippatt"
        for u in range(1, 10):
            roman["kn"].setdefault(_roman_key(stem + KN_ROMAN_UNITS[u]), tens + u)
    for h, w in KN_ROMAN_HUNDREDS.items():
        roman["kn"].setdefault(_roman_key(w), h)
    for v, w in enumerate(EN_UNITS):
        roman["en"].setdefault(w, v)
    for tens, w in EN_TENS.items():
        roman["en"].setdefault(w, tens)
        for u in range(1, 10):
            roman["en"].setdefault(f"{w}-{EN_UNITS[u]}", tens + u)
    return script, roman


SCRIPT_WORDS, ROMAN_WORDS = _build_tables()
_HUNDRED = {_norm_script(w) for w in HUNDRED_WORDS} | {_roman_key(w) for w in HUNDRED_WORDS if w.isascii()}
_THOUSAND = {_norm_script(w) for w in THOUSAND_WORDS} | {_roman_key(w) for w in THOUSAND_WORDS if w.isascii()}
_POINT = {_norm_script(w) for w in POINT_WORDS} | {_roman_key(w) for w in POINT_WORDS if w.isascii()}
_GRAM = {_norm_script(w) for w in GRAM_WORDS}
_MG = {_norm_script(w) for w in MILLIGRAM_WORDS}
_GLUE = {_norm_script(w) for w in GLUE_WORDS}

# ---------------------------------------------------------------- language


def detect_script_language(text: str) -> str | None:
    counts = {"hi": 0, "bn": 0, "kn": 0, "ta": 0}
    for ch in text:
        cp = ord(ch)
        if 0x0900 <= cp <= 0x097F:
            counts["hi"] += 1
        elif 0x0980 <= cp <= 0x09FF:
            counts["bn"] += 1
        elif 0x0C80 <= cp <= 0x0CFF:
            counts["kn"] += 1
        elif 0x0B80 <= cp <= 0x0BFF:
            counts["ta"] += 1
    best = max(counts, key=counts.get)
    return best if counts[best] else None


# ---------------------------------------------------------------- tokens

@dataclass
class Tok:
    raw: str
    kind: str            # num | digits | hundred | thousand | point | g | mg | glue | word
    value: int = 0
    digits: str = ""     # for "digits": the literal ("907", "19.907")


_TOKEN_RE = re.compile(r"\d+(?:[.,]\d+)?|[^\s\d,;:!?()\"“”/|\-–—]+(?:-[^\s\d,;:!?()\"“”/|]+)?|\.")


def _classify(word: str, lang_order: list[str]) -> Tok:
    w = _norm_script(word).strip(".").lower()
    if not w:
        return Tok(word, "point") if word == "." else Tok(word, "word")
    if w in _GRAM or w.rstrip("s") in _GRAM:
        return Tok(word, "g")
    if w in _MG:
        return Tok(word, "mg")
    if w in _GLUE:
        return Tok(word, "glue")
    if w.isascii():
        k = _roman_key(w)
        if k in _POINT:
            return Tok(word, "point")
        if k in _HUNDRED:
            return Tok(word, "hundred")
        if k in _THOUSAND:
            return Tok(word, "thousand")
        for lang in lang_order:
            table = ROMAN_WORDS[lang]
            key = w if lang == "en" else k
            if key in table:
                v = table[key]
                return Tok(word, "hundreds" if v >= 100 else "num", v)
        return Tok(word, "word")
    if w in _POINT:
        return Tok(word, "point")
    if w in _HUNDRED:
        return Tok(word, "hundred")
    if w in _THOUSAND:
        return Tok(word, "thousand")
    if w in SCRIPT_WORDS:
        v = SCRIPT_WORDS[w][1]
        return Tok(word, "hundreds" if v >= 100 else "num", v)
    for suf in BN_HUNDRED_SUFFIXES:                       # Bengali fused hundreds: নয়শো = 900
        if w.endswith(suf) and len(w) > len(suf):
            head = w[: -len(suf)]
            v = BN_HUNDRED_HEADS.get(head) or (SCRIPT_WORDS.get(head, ("", 0))[1] if head in SCRIPT_WORDS else 0)
            if v and v < 10:
                return Tok(word, "hundreds", v * 100)
    return Tok(word, "word")


def tokenize(text: str, lang: str | None = None) -> list[Tok]:
    text = text.translate(DIGIT_MAP)
    text = re.sub(r"(\d)\s*(g|gm|gms|mg)\b", r"\1 \2", text, flags=re.I)        # "19.907g" -> "19.907 g"
    order = [lang] if lang in ("hi", "bn", "kn") else []
    order += [x for x in ("hi", "bn", "kn") if x not in order] + ["en"]
    toks: list[Tok] = []
    for m in _TOKEN_RE.finditer(text):
        word = m.group(0)
        if word[0].isdigit():
            # "1,042" is a thousands separator; "19,907" too (filtered later as too heavy). Decimals use "."
            toks.append(Tok(word, "digits", digits=word.replace(",", "") if re.fullmatch(r"\d+,\d{3}", word) else word.replace(",", ".")))
        else:
            toks.append(_classify(word, order))
    return toks


# ---------------------------------------------------------------- parsing

@dataclass
class Candidate:
    grams: Decimal          # value in grams (a bare number is taken as grams)
    text: str               # the words it came from
    unit: str | None        # "g", "mg" or None when no unit was spoken
    source: str             # "digits" or "words"

    def as_dict(self) -> dict:
        return {"grams": float(self.grams), "text": self.text, "unit": self.unit, "source": self.source}


_NUMERIC = {"num", "hundred", "hundreds", "thousand"}


def _integer(toks: list[Tok], i: int) -> tuple[int | None, int, bool]:
    """Read an integer spoken in words from position i. Returns (value, next index, digit_run) where
    digit_run is True when the words were all single digits (read as a digit string, e.g. 'nau shunya saat')."""
    total = cur = 0
    seen = False
    singles: list[int] = []
    only_singles = True
    j = i
    while j < len(toks):
        t = toks[j]
        if t.kind == "num":
            if t.value < 10:
                singles.append(t.value)
            else:
                only_singles = False
            cur += t.value
        elif t.kind == "hundreds":
            only_singles = False
            cur += t.value
        elif t.kind == "hundred":
            only_singles = False
            cur = (cur or 1) * 100
        elif t.kind == "thousand":
            only_singles = False
            total += (cur or 1) * 1000
            cur = 0
        elif t.kind == "glue" and seen and j + 1 < len(toks) and toks[j + 1].kind in _NUMERIC:
            j += 1
            continue
        else:
            break
        seen = True
        j += 1
    if not seen:
        return None, i, False
    if only_singles and len(singles) > 1:
        return int("".join(map(str, singles))), j, True
    return total + cur, j, False


def _decimal_part(toks: list[Tok], i: int) -> tuple[str | None, int]:
    """Digits after 'point': literal digits, a single-digit run, or a compound number; leading zeros kept."""
    if i < len(toks) and toks[i].kind == "digits" and toks[i].digits.isdigit():
        return toks[i].digits, i + 1
    zeros = 0
    while i < len(toks) and toks[i].kind == "num" and toks[i].value == 0:
        zeros += 1
        i += 1
    value, j, digit_run = _integer(toks, i)
    if value is None:
        return ("0" * zeros or None), i
    if digit_run:
        start = i
        return "0" * zeros + "".join(str(toks[k].value) for k in range(start, j) if toks[k].kind == "num"), j
    return "0" * zeros + str(value), j


def _unit(toks: list[Tok], j: int) -> tuple[str | None, int]:
    if j < len(toks) and toks[j].kind in ("g", "mg"):
        return toks[j].kind, j + 1
    return None, j


def parse_numbers(text: str, lang: str | None = None) -> list[Candidate]:
    """Every number in the transcript, as gram candidates, in the order spoken."""
    lang = lang or detect_script_language(text)
    toks = tokenize(text, lang)
    out: list[Candidate] = []
    i = 0
    while i < len(toks):
        t = toks[i]
        start = i
        if t.kind == "digits":
            lit = t.digits
            j = i + 1
            if "." not in lit and j < len(toks) and toks[j].kind == "point":   # "19 point 907" / "19 point nau sau saat"
                dec, k = _decimal_part(toks, j + 1)
                if dec:
                    lit, j = f"{lit}.{dec}", k
            value, source = Decimal(lit), "digits"
        elif t.kind in _NUMERIC:
            iv, j, digit_run = _integer(toks, i)
            if iv is None:
                i += 1
                continue
            lit = str(iv) if not digit_run else "".join(str(toks[k].value) for k in range(i, j) if toks[k].kind == "num")
            if j < len(toks) and toks[j].kind == "point":
                dec, k = _decimal_part(toks, j + 1)
                if dec:
                    lit, j = f"{lit}.{dec}", k
            value, source = Decimal(lit), "words"
        else:
            i += 1
            continue

        unit, j = _unit(toks, j)
        if unit is None and j < len(toks) and _norm_script(toks[j].raw).lower().strip(".") in DAY_WORDS:
            unit = "days"                                    # "teen din": a day count, never a weight
        # "19 gram 907 milligram"
        if unit == "g" and j < len(toks) and (toks[j].kind == "digits" or toks[j].kind in _NUMERIC):
            if toks[j].kind == "digits" and toks[j].digits.isdigit():
                mg_val, k = int(toks[j].digits), j + 1
            else:
                mg_val, k, _ = _integer(toks, j)
            mg_unit, k2 = _unit(toks, k)
            if mg_val is not None and mg_unit == "mg" and mg_val < 1000:
                value, j = value + Decimal(mg_val) / 1000, k2
        grams = value / 1000 if unit == "mg" else value
        out.append(Candidate(grams, " ".join(x.raw for x in toks[start:j]), unit, source))
        i = max(j, i + 1)
    return out


def weight_candidates(text: str, lang: str | None = None, exclude: set[int] | None = None) -> list[Candidate]:
    """Numbers that could be a gold weight: 0.001 g to 5 kg, not an order code or a phone-length number."""
    exclude = exclude or set()
    out = []
    for c in parse_numbers(text, lang):
        if c.unit == "days" or c.grams <= 0 or c.grams > 5000:
            continue
        if c.unit is None and c.grams == c.grams.to_integral_value() and int(c.grams) in exclude:
            continue            # "1042" said as the order number, not a weight
        out.append(c)
    return out


def delay_days(text: str, lang: str | None = None) -> int | None:
    """'3 din', 'তিন দিন', 'ಮೂರು ದಿನ', 'two days' -> days."""
    toks = tokenize(text, lang or detect_script_language(text))
    for i in range(1, len(toks)):
        if _norm_script(toks[i].raw).lower().strip(".") in DAY_WORDS:
            p = toks[i - 1]
            if p.kind == "digits" and p.digits.isdigit():
                return int(p.digits)
            if p.kind == "num":
                return p.value
    return None
