"""Every GST code, rate and template constant in one place (build.md 5.6, 5.7).

!! Have a CA or the GST portal confirm the HSN/SAC codes and rates before the demo or any real use.
   Values below are the prototype's working assumptions, not tax advice.
"""
from dataclasses import dataclass

# --- goods and services -----------------------------------------------------------------------
HSN_GOLD = "7108"            # gold, unwrought or semi-manufactured (sent to the karigar)
HSN_ARTICLE = "7113"         # articles of jewellery (finished piece back)
HSN_SCRAP = "7112"           # waste and scrap of precious metal (scrap back)
SAC_JOB_WORK = "998892"      # jewellery manufacturing services (SAC 9988 group): job-work charge
UQC = "GMS"                  # unit quantity code: grammes (build.md 5.6)
UQC_ITC04 = "GMS-GRAMMES"    # how the UQC appears in the ITC-04 offline tool's drop-down (master data)

RATE_GOLD_PPT = 30           # GST on gold: 3 % (1.5 % CGST + 1.5 % SGST, or 3 % IGST)
RATE_JOB_WORK_PPT = 50       # GST on job-work charges for jewellery: 5 % (used by settlement, M11)

# Value printed on a challan = fine gold x this rate. A shop sets today's rate in production;
# the prototype uses a fixed demo figure and prints it on the challan so nobody mistakes it.
DEMO_GOLD_RATE_PAISE_PER_G_FINE = 13_000_00   # Rs 13,000 per g of 999 gold (demo setting)

# --- Rule 55 / ITC-04 format rules from the GSTN offline tool --------------------------------
CHALLAN_NUMBER_MAX = 16      # alphanumeric with "/" and "-", at most 16 characters
CHALLAN_PREFIX = "DC"
ITC04_DESC_MAX_TABLE4 = 50
ITC04_DESC_MAX_TABLE5 = 70
ITC04_QTY_DECIMALS = 2       # the tool accepts 13 digits and 2 decimals

COPIES = ("Original for consignee", "Duplicate for transporter", "Triplicate for consigner")  # Rule 55(2)

STATES = {  # GST state codes used in the demo cluster and the migrant corridors it draws from
    "19": "West Bengal", "27": "Maharashtra", "29": "Karnataka", "32": "Kerala", "33": "Tamil Nadu",
    "36": "Telangana", "37": "Andhra Pradesh", "09": "Uttar Pradesh", "10": "Bihar", "24": "Gujarat",
}

PROCESS_NAMES = {
    "filigree": "Filigree work", "casting": "Casting", "stone_setting": "Stone setting",
    "chain": "Chain making", "polishing": "Polishing", "enamel": "Enamel work",
}


def state_label(code: str | None) -> str:
    """'29' -> '29-Karnataka' (the ITC-04 tool's state format)."""
    if not code:
        return ""
    return f"{code}-{STATES.get(code, 'State ' + code)}"


# --- GSTIN check digit (public GSTN algorithm: base-36, alternating weights 1 and 2) ----------
_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def gstin_check_digit(first14: str) -> str:
    total = 0
    for i, c in enumerate(first14.upper()):
        product = _CHARS.index(c) * (1 if i % 2 == 0 else 2)
        total += product // 36 + product % 36
    return _CHARS[(36 - total % 36) % 36]


@dataclass(frozen=True)
class GstinCheck:
    ok: bool
    reason: str = ""


def check_gstin(gstin: str | None) -> GstinCheck:
    if not gstin:
        return GstinCheck(False, "missing")
    g = gstin.strip().upper()
    if len(g) != 15 or not all(c in _CHARS for c in g):
        return GstinCheck(False, "must be 15 letters and digits")
    if not g[:2].isdigit():
        return GstinCheck(False, "must start with the 2-digit state code")
    if gstin_check_digit(g[:14]) != g[14]:
        return GstinCheck(False, "check digit does not match")
    return GstinCheck(True)


def state_of(gstin: str | None) -> str | None:
    return gstin[:2] if gstin and check_gstin(gstin).ok else None
