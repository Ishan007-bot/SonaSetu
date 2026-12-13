"""GST details for the demo shop and karigars, and challans for entries seeded before M5.

All GSTINs are invented but structurally valid (correct state code and check digit), so the
challan and ITC-04 checks can be shown passing and failing honestly. Idempotent.
"""
from sqlalchemy.orm import Session

from app import gst
from app.domain import challan
from app.models import Karigar, Shop
from data.synth import drafts
from data.synth.hero import KARIGAR_ID, SHOP_ID


def demo_gstin(state: str, pan: str, entity: str = "1") -> str:
    first14 = f"{state}{pan}{entity}Z"
    return first14 + gst.gstin_check_digit(first14)


SHOP_GSTIN = demo_gstin("29", "AAPFS4210K")          # Swarnarekha Jewellers (demo), a firm
KARIGAR_4_GSTIN = demo_gstin("29", "ABCPA7716L")     # Lakshmi Achar (demo): registered job worker


def seed_compliance(session: Session) -> list[str]:
    shop = session.get(Shop, SHOP_ID)
    if shop is not None and not shop.gstin:
        shop.gstin = SHOP_GSTIN
    for kid in (KARIGAR_ID, drafts._id("karigar-2"), drafts._id("karigar-3"), drafts._id("karigar-4")):
        k = session.get(Karigar, kid)
        if k is not None and not k.state_code:
            k.state_code = "29"          # workshops are in Bengaluru, whatever the karigar's home state
    k4 = session.get(Karigar, drafts._id("karigar-4"))
    if k4 is not None and not k4.gstin:
        k4.gstin = KARIGAR_4_GSTIN
    session.flush()
    made = challan.backfill(session)
    session.commit()
    return made
