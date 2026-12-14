"""A refiner slip photo on demand (end-to-end tests, demos without a real slip). Synthetic.

    python -m data.synth.slip_photo --customer "Test Karigar (e2e)" --fine-mg 350 --from 2026-11-01 --to 2026-12-14
prints the path of data/synth/refiner_samples/test/<lot>.jpg; the lot number is new each time.
"""
import argparse
import secrets
from datetime import date
from pathlib import Path

import numpy as np

from data.synth import slips

OUT = Path("data/synth/refiner_samples/test")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--customer", required=True)
    ap.add_argument("--fine-mg", type=int, required=True)
    ap.add_argument("--fineness", type=int, default=640)
    ap.add_argument("--from", dest="start", required=True)
    ap.add_argument("--to", dest="end", required=True)
    args = ap.parse_args()
    rng = np.random.default_rng(secrets.randbits(32))
    end = date.fromisoformat(args.end)
    v = slips.values(rng, customer=args.customer.replace(" (e2e)", ""), fine_mg=args.fine_mg, fineness=args.fineness,
                     slip_date=end, period=(date.fromisoformat(args.start), end), refiner=1,
                     lot_no=f"SW/{end:%y%m}/{secrets.randbelow(9000) + 1000}")
    v["date_style"] = 0
    im, _ = slips.render(v, rng, "receipt", strength=0.5)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{v['lot_no'].replace('/', '-')}.jpg"
    im.save(path, quality=90)
    print(path.as_posix())


if __name__ == "__main__":
    main()
