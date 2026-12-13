"""A separate shop for the automated tests, so test runs never add orders to the demo shop.

Playwright and the photo generator create their draft orders here. Invented and synthetic.
Idempotent.
"""
import uuid
from datetime import datetime

from sqlalchemy.orm import Session

from app.models import Karigar, Shop, Terms, User
from data.synth.compliance import demo_gstin
from data.synth.hero import IST


def _id(name: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"sonasetu/synthetic/test-bench/{name}")


SHOP_ID, KARIGAR_ID = _id("shop"), _id("karigar")
SHOP_NAME = "Test Bench Jewellers (e2e)"


def seed_test_bench(session: Session) -> bool:
    if session.get(Shop, SHOP_ID) is not None:
        return False
    session.add(Shop(id=SHOP_ID, name=SHOP_NAME, gstin=demo_gstin("29", "AAQFT0001B"), state_code="29",
                     address="Test bench, Bengaluru (synthetic)", language="en", synthetic=True))
    session.add(User(id=_id("karigar-user"), role="karigar", name="Test Karigar (e2e)", language="bn", synthetic=True))
    session.flush()
    session.add(Karigar(id=KARIGAR_ID, user_id=_id("karigar-user"), workshop_address="Test workshop, Bengaluru (synthetic)",
                        skills=["filigree"], languages=["bn"], state_code="29", synthetic=True))
    session.flush()
    session.add(Terms(id=_id("terms"), shop_id=SHOP_ID, karigar_id=KARIGAR_ID, process="filigree",
                      wastage_allowance_ppt=40, labour_rate_paise_per_g=35000, sweepings_owner="karigar",
                      agreed_at=datetime(2026, 4, 1, 11, 0, tzinfo=IST), synthetic=True))
    session.commit()
    return True
