"""Seed demo data: `python -m data.synth.generate --seed 42` (build.md section 14).

M2 seeds the hero order A-1042; M4 adds draft orders A-1043..A-1046 for the Issue gold demo.
M5 adds GST details, challans for existing entries, and a separate shop for automated tests. M9 adds six months of
history (10 shops, 50 karigars, about 1,800 orders, build.md section 10) and fits the wastage model on it.
"""
import argparse
import json

from app.db import SessionLocal
from app.domain import massbalance, wastage
from app.models import WastageParams
from data.synth.compliance import seed_compliance
from data.synth.drafts import seed_drafts
from data.synth.hero import seed_hero
from data.synth import hero_lot
from data.synth.history import seed_history
from data.synth.test_bench import seed_test_bench


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42, help="random seed (used by the full generator)")
    parser.add_argument("--no-fit", action="store_true", help="skip fitting the wastage model")
    args = parser.parse_args()
    with SessionLocal() as session:
        order = seed_hero(session)
        b = massbalance.order_balance(session, order.id)
        drafts = seed_drafts(session)
        made = seed_compliance(session)
        bench = seed_test_bench(session)
        history = seed_history(session, args.seed)
        fit = None
        if not args.no_fit and (history is not None or session.query(WastageParams).count() == 0):
            fit = wastage.fit(session, seed=args.seed)          # build.md 5.5: fit after seeding
        lot = hero_lot.write(session)                            # M10: the hero slip, not yet confirmed
    print(f"{order.code}: issued {b['issued']} mg fine, observed loss {b['observed_loss']} mg "
          f"({b['wastage_ppt'] / 10:.1f}%), status {order.status}")
    print(f"draft orders added: {', '.join(drafts) or 'none (already there)'}")
    print(f"challans created: {', '.join(made) or 'none needed'}")
    print(f"test bench shop: {'added' if bench else 'already there'}")
    print(f"history: {json.dumps(history) if history else 'already there'}")
    print(f"refiner: hero slip {lot['slip']} prints {lot['recovered_mg']} mg fine (A-1042 gets 620 mg on confirm)")
    if fit:
        print(f"wastage model: {json.dumps({k: fit[k] for k in ('fitted', 'returns', 'groups', 'rhat_max', 'processes') if k in fit})}")


if __name__ == "__main__":
    main()
