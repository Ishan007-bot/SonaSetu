"""The hero refiner lot (plan.md 5: A-1042's 6.5% unexplained falls to 3.1%; build.md 5.4 test 4; M10).

Subrata Das works for two jewellers: Swarnarekha (A-1042, filigree) and Kanaka (casting). His sweepings for
1 Nov - 4 Dec 2026 went to Sri Lakshmi Refinery as one lot, and he declares 4.000 g of fine gold worked outside
SonaSetu in that period. The recovered gold printed on the slip is chosen so that build.md's allocation gives A-1042
exactly 620 mg (1.185 g observed loss -> 0.565 g unexplained, 3.1%), as build.md 5.4 asks ("tune the seed").

The lot is NOT confirmed here: confirming it on the refiner page is the demo moment. This writes the slip photo and
data/synth/refiner_samples/samples.json, which the refiner page offers as ready slips.

    python -m data.synth.hero_lot                       # also run by data.synth.generate
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
from sqlalchemy.orm import Session

from data.synth import hero, slips
from app.domain import allocation

OUT = Path("data/synth/refiner_samples")
PERIOD = (date(2026, 11, 1), date(2026, 12, 4))
SLIP_DATE = date(2026, 12, 4)
LOT_NO = "LOT/2612/0457"
FINENESS = 612
OFF_PLATFORM_MG = 4_000
TARGET_MG = 620


def printed_fine(r: int, fineness: int) -> int:
    return round(round(r * 1000 / fineness) * fineness / 1000)


def solve(session: Session, karigar_id=hero.KARIGAR_ID, target=TARGET_MG, code=hero.HERO_CODE) -> int:
    """The smallest recovered amount the slip can print for which A-1042's share is exactly the target."""
    cands = allocation.candidates(session, karigar_id, *PERIOD)
    me = next(c for c in cands if c["code"] == code)
    w_total = sum(c["weight"] for c in cands) + OFF_PLATFORM_MG * allocation.OFF_PLATFORM_DUST_PPM
    guess = int(target * w_total / me["weight"])
    for r in range(max(target, guess - 400), guess + 4000):
        if printed_fine(r, FINENESS) != r:
            continue
        if allocation.plan(session, karigar_id, *PERIOD, r, OFF_PLATFORM_MG)["orders"][
                [c["code"] for c in cands].index(code)]["share_mg"] == target:
            return r
    raise RuntimeError("no recovered amount gives the hero order its target share")


def write(session: Session, out: Path = OUT) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    r = solve(session)
    name = allocation.karigar_name(session, hero.KARIGAR_ID) or "Subrata Das"
    rng = np.random.default_rng(457)
    v = slips.values(rng, customer=name.replace(" (demo)", ""), fine_mg=r, fineness=FINENESS, slip_date=SLIP_DATE,
                     period=PERIOD, refiner=0, lot_no=LOT_NO)
    v["date_style"] = 0
    im, layout = slips.render(v, rng, "certificate", strength=0.55)
    im.save(out / "hero_A-1042.jpg", quality=90)
    lab = slips.label(v, "hero_A-1042.jpg", layout)

    # a second ready slip whose arithmetic does not add up, to show the page catching it
    rng2 = np.random.default_rng(458)
    w = slips.values(rng2, customer=name.replace(" (demo)", ""), fine_mg=r, fineness=FINENESS, slip_date=SLIP_DATE,
                     period=PERIOD, refiner=3, lot_no="RL/2612/0911")
    w["fine_mg"] = w["fine_mg"] + 410                                  # a misprint: 0.410 g more than gross x fineness
    im2, layout2 = slips.render(w, rng2, "receipt", strength=0.6)
    im2.save(out / "misprint.jpg", quality=90)
    lab2 = slips.label(w, "misprint.jpg", layout2)

    samples = [
        {"id": "hero", "file": "hero_A-1042.jpg", "title": "Sri Lakshmi Refinery · LOT/2612/0457",
         "note": "Subrata Das's sweepings, 1 Nov - 4 Dec: A-1042 and a Kanaka order", "karigar_id": str(hero.KARIGAR_ID),
         "declared_off_platform_mg": OFF_PLATFORM_MG, "label": lab.__dict__},
        {"id": "misprint", "file": "misprint.jpg", "title": "Navaratna Melting Works · RL/2612/0911",
         "note": "the fine gold printed does not match gross x fineness", "karigar_id": str(hero.KARIGAR_ID),
         "declared_off_platform_mg": OFF_PLATFORM_MG, "label": lab2.__dict__},
    ]
    (out / "samples.json").write_text(json.dumps(samples, indent=1), encoding="utf-8")
    return {"recovered_mg": r, "slip": str(out / "hero_A-1042.jpg"), "samples": len(samples)}


def main() -> None:
    from app.db import SessionLocal
    with SessionLocal() as s:
        print(write(s))


if __name__ == "__main__":
    main()
