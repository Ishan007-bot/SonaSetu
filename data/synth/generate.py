"""Seed demo data: `python -m data.synth.generate --seed 42` (build.md section 14).

M2 seeds the hero order A-1042; M4 adds draft orders A-1043..A-1046 for the Issue gold demo. The full generator (10 shops, 50 karigars,
6 months, build.md section 10) is added with the wastage model work.
"""
import argparse

from app.db import SessionLocal
from app.domain import massbalance
from data.synth.drafts import seed_drafts
from data.synth.hero import seed_hero


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42, help="random seed (used by the full generator)")
    parser.parse_args()
    with SessionLocal() as session:
        order = seed_hero(session)
        b = massbalance.order_balance(session, order.id)
        drafts = seed_drafts(session)
    print(f"{order.code}: issued {b['issued']} mg fine, observed loss {b['observed_loss']} mg "
          f"({b['wastage_ppt'] / 10:.1f}%), status {order.status}")
    print(f"draft orders added: {', '.join(drafts) or 'none (already there)'}")


if __name__ == "__main__":
    main()
