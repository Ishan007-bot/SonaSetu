"""Draft orders for the Issue gold demo (M4): same shop as A-1042, more karigars.

All names are invented; every row is marked synthetic. Idempotent.
"""
import hashlib
import uuid
from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Karigar, Order, Terms, User
from data.synth.hero import IST, KARIGAR_ID, SHOP_ID

KARIGARS = [  # key, name, language(s), skills, workshop
    ("karigar-2", "Ananya Pal (demo)", ["bn", "hi"], ["casting", "chain"], "Chickpet, Bengaluru (synthetic)"),
    ("karigar-3", "Mohammed Irfan (demo)", ["hi", "kn"], ["stone_setting"], "Nagarthpet, Bengaluru (synthetic)"),
    ("karigar-4", "Lakshmi Achar (demo)", ["kn"], ["chain", "filigree"], "Avenue Road, Bengaluru (synthetic)"),
]
DRAFTS = [  # code, karigar key ("hero" = Subrata), process, design, pieces, due, occasion
    ("A-1043", "hero", "filigree", "Filigree jhumka pair", 2, date(2026, 12, 14), date(2026, 12, 18)),
    ("A-1044", "karigar-2", "casting", "Temple bangle set", 4, date(2026, 12, 20), date(2026, 12, 24)),
    ("A-1045", "karigar-3", "stone_setting", "Ruby pendant", 1, date(2026, 12, 13), date(2026, 12, 15)),
    ("A-1046", "karigar-4", "chain", "Rope chain 22 inch", 1, date(2026, 12, 28), date(2027, 1, 2)),
]
TERMS = [  # karigar key, process, allowance ppt, labour paise/g, sweepings owner
    ("karigar-2", "casting", 25, 28000, "jeweller"),
    ("karigar-3", "stone_setting", 15, 42000, "karigar"),
    ("karigar-4", "chain", 30, 30000, "karigar"),
]


def _id(name: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"sonasetu/synthetic/drafts/{name}")


def qr_token(code: str) -> str:
    return hashlib.sha256(f"sonasetu-draft-{code}".encode()).hexdigest()[:16]


def seed_drafts(session: Session) -> list[str]:
    created = []
    for key, name, langs, skills, addr in KARIGARS:
        if session.get(Karigar, _id(key)) is None:
            session.add(User(id=_id(key + "-user"), role="karigar", name=name, language=langs[0],
                             synthetic=True))
            session.flush()
            session.add(Karigar(id=_id(key), user_id=_id(key + "-user"), workshop_address=addr,
                                skills=skills, languages=langs, synthetic=True))
    session.flush()
    for key, process, allowance, labour, owner in TERMS:
        if session.get(Terms, _id(f"terms-{key}-{process}")) is None:
            session.add(Terms(id=_id(f"terms-{key}-{process}"), shop_id=SHOP_ID, karigar_id=_id(key),
                              process=process, wastage_allowance_ppt=allowance,
                              labour_rate_paise_per_g=labour, sweepings_owner=owner,
                              agreed_at=datetime(2026, 4, 1, 11, 0, tzinfo=IST), synthetic=True))
    for code, key, process, design, pieces, due, occasion in DRAFTS:
        if session.scalar(select(Order).where(Order.code == code)) is not None:
            continue
        session.add(Order(id=_id(code), code=code, shop_id=SHOP_ID,
                          karigar_id=KARIGAR_ID if key == "hero" else _id(key),
                          process=process, design=design, pieces=pieces, due_date=due,
                          occasion_date=occasion, status="draft", qr_token=qr_token(code),
                          synthetic=True))
        created.append(code)
    session.commit()
    return created
