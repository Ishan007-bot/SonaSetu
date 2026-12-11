"""Hero order A-1042, seeded so the prototype reproduces the deck (plan.md section 5).

Issued   19.907 g at 916 -> 18.235 g fine
Piece    17.794 g at 916 -> 16.299 g fine
Scrap     0.820 g at 916 ->  0.751 g fine
Observed loss  18.235 - 16.299 - 0.751 = 1.185 g fine = 6.5 %

The refiner recovery (0.620 g, which brings unexplained loss to 3.1 %) is added in M10.
All names and places are invented; every row is marked synthetic.
"""
import hashlib
import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.domain import ledger
from app.models import Karigar, Order, Shop, Terms, User

HERO_CODE = "A-1042"
IST = timezone(timedelta(hours=5, minutes=30))

ISSUE_GROSS_MG, PIECE_GROSS_MG, SCRAP_GROSS_MG, PURITY_PPT = 19907, 17794, 820, 916


def _id(name: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"sonasetu/synthetic/hero/{name}")


SHOP_ID, JEWELLER_ID, KARIGAR_USER_ID, KARIGAR_ID = (
    _id("shop"), _id("jeweller"), _id("karigar-user"), _id("karigar"))


def seed_hero(session: Session) -> Order:
    """Create the hero shop, karigar, terms, order and its ledger entries. Idempotent."""
    existing = session.scalar(select(Order).where(Order.code == HERO_CODE))
    if existing is not None:
        return existing

    session.add(Shop(id=SHOP_ID, name="Swarnarekha Jewellers (demo)", state_code="29",
                     address="Avenue Road, Bengaluru (synthetic)", language="kn", synthetic=True))
    session.add(User(id=JEWELLER_ID, shop_id=SHOP_ID, role="jeweller",
                     name="Ravi Shankar (demo)", language="kn", synthetic=True))
    session.add(User(id=KARIGAR_USER_ID, role="karigar", name="Subrata Das (demo)",
                     language="bn", synthetic=True))
    session.flush()
    session.add(Karigar(id=KARIGAR_ID, user_id=KARIGAR_USER_ID,
                        workshop_address="Nagarthpet, Bengaluru (synthetic)",
                        skills=["filigree", "casting"], languages=["bn", "hi"], synthetic=True))
    session.flush()
    session.add(Terms(id=_id("terms-filigree"), shop_id=SHOP_ID, karigar_id=KARIGAR_ID,
                      process="filigree", wastage_allowance_ppt=40,          # 4.0 %
                      labour_rate_paise_per_g=35000,                        # Rs 350 per g
                      sweepings_owner="karigar",
                      agreed_at=datetime(2026, 4, 1, 11, 0, tzinfo=IST), synthetic=True))
    order = Order(id=_id("order"), code=HERO_CODE, shop_id=SHOP_ID, karigar_id=KARIGAR_ID,
                  process="filigree", design="Bridal filigree necklace", pieces=1,
                  occasion_date=date(2026, 12, 10), due_date=date(2026, 12, 5),
                  status="draft", qr_token=hashlib.sha256(b"sonasetu-hero-A-1042").hexdigest()[:16],
                  synthetic=True)
    session.add(order)
    session.flush()

    ledger.append(session, SHOP_ID, kind="ISSUE", order_id=order.id,
                  gross_mg=ISSUE_GROSS_MG, purity_ppt=PURITY_PPT,
                  client_created_at=datetime(2026, 11, 20, 10, 30, tzinfo=IST), synthetic=True)
    order.status = "issued"
    ledger.append(session, SHOP_ID, kind="RETURN_PIECE", order_id=order.id,
                  gross_mg=PIECE_GROSS_MG, purity_ppt=PURITY_PPT,
                  client_created_at=datetime(2026, 12, 3, 17, 45, tzinfo=IST), synthetic=True)
    ledger.append(session, SHOP_ID, kind="RETURN_SCRAP", order_id=order.id,
                  gross_mg=SCRAP_GROSS_MG, purity_ppt=PURITY_PPT,
                  client_created_at=datetime(2026, 12, 3, 17, 47, tzinfo=IST), synthetic=True)
    order.status = "returned"
    session.commit()
    return order
