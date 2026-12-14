"""Wastage ranges and flags (build.md 5.5; M9).

Every return is one observation: y = logit(observed loss / issued), in fine gold. The hierarchical model (fitted by
ml/wastage/fit_pymc.py, nightly and after seeding) gives each karigar x process a usual range: the 10th to 90th
percentile of what their next return should lose (FLAG_PERCENTILE). Between fits, the returns since the fit update that range at
once (a conjugate normal update with the fitted spreads). A return is judged against a range that does not include
itself.

Flags (never an accusation):
  outside_usual_range   loss above the 90th percentile -> the Wastage Explainer says why and what to check

FLAG_PERCENTILE is 90, not build.md's 95: on 500 held-out synthetic returns p95 caught 0.842 of planted over-losses
(precision 1.0), short of plan.md's recall 0.9 at precision 0.8; p90 gives 0.921 at 0.946 (ml/eval/eval_wastage.py).
A flag blocks nothing and blames no one, so one extra look in ~20 returns costs less than a missed loss.
  above_allowance       within the usual range but above the agreed allowance -> a terms question, not behaviour
"""
from __future__ import annotations

import math
import uuid
from datetime import datetime, timezone
from statistics import NormalDist

import numpy as np
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.domain import massbalance
from app.ml import wastage_model as wm
from app.models import Order, Terms, WastageParams

PROCESSES = ("casting", "filigree", "stone_setting", "chain")
PROCESS_ROW = uuid.UUID(int=0)          # wastage_params row holding a process's prior for a new karigar
FLAG_PERCENTILE = 90                    # the usual range is the 10th to the 90th percentile
Z_FLAG = NormalDist().inv_cdf(FLAG_PERCENTILE / 100)     # 1.2816

# Before any fit: medians from published wastage-charge ranges (build.md 10: 2-6 %), with the generator's spreads.
DEFAULTS = {"casting": 20, "filigree": 50, "stone_setting": 25, "chain": 30}    # median loss, ppt
DEFAULT_TAU, DEFAULT_SIGMA = 0.35, 0.2


def observations(session: Session, *, karigar_id=None, process: str | None = None, after: datetime | None = None,
                 exclude_order=None, before: datetime | None = None) -> list[dict]:
    """One row per returned order: issued and observed loss in fine mg, and when the piece came back."""
    q = """
      SELECT o.id AS order_id, o.code, o.karigar_id, o.process,
             SUM(CASE WHEN e.kind = 'ISSUE' THEN e.fine_mg ELSE 0 END) AS issued,
             SUM(CASE WHEN e.kind = 'RETURN_PIECE' THEN e.fine_mg ELSE 0 END) AS piece,
             SUM(CASE WHEN e.kind = 'RETURN_SCRAP' THEN e.fine_mg ELSE 0 END) AS scrap,
             MAX(CASE WHEN e.kind = 'RETURN_PIECE' THEN COALESCE(e.client_created_at, e.created_at) END) AS at
      FROM orders o JOIN ledger_entries e ON e.order_id = o.id
      WHERE o.process IS NOT NULL AND o.karigar_id IS NOT NULL
        {where}
      GROUP BY o.id
      HAVING SUM(CASE WHEN e.kind = 'RETURN_PIECE' THEN 1 ELSE 0 END) > 0
         AND SUM(CASE WHEN e.kind = 'ISSUE' THEN e.fine_mg ELSE 0 END) > 0
    """
    where, args = [], {}
    if karigar_id is not None:
        where.append("AND o.karigar_id = :k")
        args["k"] = karigar_id
    if process is not None:
        where.append("AND o.process = :p")
        args["p"] = process
    if exclude_order is not None:
        where.append("AND o.id <> :x")
        args["x"] = exclude_order
    rows = session.execute(text(q.format(where=" ".join(where))), args).mappings().all()
    out = []
    for r in rows:
        if after is not None and r["at"] is not None and r["at"] <= after:
            continue
        if before is not None and r["at"] is not None and r["at"] >= before:
            continue
        out.append({**dict(r), "loss": max(0, int(r["issued"]) - int(r["piece"]) - int(r["scrap"])),
                    "issued": int(r["issued"])})
    return out


# ---------------------------------------------------------------- fit (nightly, after seeding)
def build_data(obs: list[dict]) -> tuple[wm.Data, list[tuple]]:
    groups = sorted({(o["karigar_id"], o["process"]) for o in obs if o["process"] in PROCESSES},
                    key=lambda g: (str(g[0]), g[1]))
    gi = {g: i for i, g in enumerate(groups)}
    keep = [o for o in obs if (o["karigar_id"], o["process"]) in gi]
    d = wm.Data(y=wm.to_y([o["loss"] for o in keep], [o["issued"] for o in keep]),
                obs_kp=np.array([gi[(o["karigar_id"], o["process"])] for o in keep], dtype=int),
                kp_proc=np.array([PROCESSES.index(g[1]) for g in groups], dtype=int), n_proc=len(PROCESSES))
    return d, groups


def fit(session: Session, *, sampler: str = "numpy", seed: int = 42, draws: int = 1000, tune: int = 1000,
        chains: int = 4, posterior: dict | None = None) -> dict:
    """Fit on every return so far and write wastage_params. `posterior` lets fit_pymc.py pass PyMC's draws."""
    obs = observations(session)
    if len(obs) < 20:
        return {"fitted": False, "reason": f"only {len(obs)} returns"}
    d, groups = build_data(obs)
    post = posterior or wm.gibbs(d, chains=chains, tune=tune, draws=draws, seed=seed)
    s = wm.summarise(post, d, seed=seed)
    now = datetime.now(timezone.utc)
    session.execute(text("DELETE FROM wastage_params"))
    for (k, p), g in zip(groups, s["groups"]):
        session.add(WastageParams(karigar_id=k, process=p, fitted_at=now, source=sampler, **g))
    for p, g in zip(PROCESSES, s["processes"]):
        session.add(WastageParams(karigar_id=PROCESS_ROW, process=p, fitted_at=now, source=sampler, **g))
    session.commit()
    return {"fitted": True, "returns": len(d.y), "groups": len(groups), "sampler": sampler,
            "rhat_max": max(s["rhat"].values()), "rhat": s["rhat"],
            "processes": {p: {k: g[k] for k in ("p05_ppt", "p50_ppt", "p95_ppt", "n")}
                          for p, g in zip(PROCESSES, s["processes"])}}


# ---------------------------------------------------------------- range for one karigar x process
def _prior(session: Session, karigar_id, process: str) -> tuple[float, float, float, str, datetime | None, int]:
    row = session.get(WastageParams, (karigar_id, process))
    if row is not None and row.mu_logit is not None:
        return row.mu_logit, row.var_logit, row.sigma_logit or DEFAULT_SIGMA, "fitted", row.fitted_at, row.n or 0
    prow = session.get(WastageParams, (PROCESS_ROW, process))
    if prow is not None and prow.mu_logit is not None:
        return prow.mu_logit, prow.var_logit, prow.sigma_logit or DEFAULT_SIGMA, "process", prow.fitted_at, 0
    med = DEFAULTS.get(process, 40) / 1000
    return float(wm.logit(med)), DEFAULT_TAU ** 2, DEFAULT_SIGMA, "default", None, 0


def range_from(m: float, v: float, sigma: float, ys: list[float]) -> tuple[float, float]:
    """Conjugate normal update of theta with new observations; returns (mean, predictive sd) on the logit scale."""
    prec = 1 / v + len(ys) / sigma ** 2
    mean = (m / v + sum(ys) / sigma ** 2) / prec
    return mean, math.sqrt(1 / prec + sigma ** 2)


def range_for(session: Session, karigar_id, process: str, *, exclude_order=None) -> dict:
    m, v, sigma, basis, fitted_at, n_fit = _prior(session, karigar_id, process)
    # returns not yet in the prior: since the fit for a fitted group; all of them for a karigar new to the fit
    newer = observations(session, karigar_id=karigar_id, process=process, exclude_order=exclude_order,
                         after=fitted_at if basis == "fitted" else None)
    if basis == "fitted" and exclude_order is not None:
        # the fit may already contain this very return: take it back out so a return is never its own yardstick
        this = [o for o in observations(session, karigar_id=karigar_id, process=process)
                if o["order_id"] == exclude_order and (fitted_at is None or o["at"] is None or o["at"] <= fitted_at)]
        if this and n_fit > 1:
            y0 = float(wm.to_y([this[0]["loss"]], [this[0]["issued"]])[0])
            prec = 1 / v - 1 / sigma ** 2
            if prec > 1e-6:
                m, v = (m / v - y0 / sigma ** 2) / prec, 1 / prec
    ys = [float(y) for y in wm.to_y([o["loss"] for o in newer], [o["issued"] for o in newer])] if newer else []
    mean, sd = range_from(m, v, sigma, ys)
    ppt = lambda x: int(round(1000 * float(wm.expit(x))))  # noqa: E731
    return {"low_ppt": ppt(mean - Z_FLAG * sd), "typical_ppt": ppt(mean), "high_ppt": ppt(mean + Z_FLAG * sd),
            "percentile": FLAG_PERCENTILE,
            "basis": basis, "history": n_fit + len(ys), "since_fit": len(ys),
            "fitted_at": fitted_at.isoformat() if fitted_at else None}


def assess(session: Session, order: Order) -> dict:
    """Balance, usual range and flags for one order (a return is judged against a range without itself)."""
    b = massbalance.order_balance(session, order.id)
    terms = session.query(Terms).filter(Terms.shop_id == order.shop_id, Terms.karigar_id == order.karigar_id,
                                        Terms.process == order.process).first()
    rng = range_for(session, order.karigar_id, order.process, exclude_order=order.id) if order.karigar_id else None
    flags: list[str] = []
    returned = b["piece"] > 0
    if returned and rng is not None:
        if b["wastage_ppt"] > rng["high_ppt"]:
            flags.append("outside_usual_range")
        elif terms is not None and b["wastage_ppt"] > terms.wastage_allowance_ppt:
            flags.append("above_allowance")
    return {"balance": b, "range": rng, "returned": returned,
            "allowance_ppt": terms.wastage_allowance_ppt if terms else None,
            "sweepings_owner": terms.sweepings_owner if terms else None,
            "flags": flags}
