"""Fit the wastage ranges (build.md 5.5) and write wastage_params.

    docker compose exec api python ml/wastage/fit_pymc.py              # PyMC if installed, else the NumPy sampler
    docker compose exec api python -m ml.wastage.fit_pymc --sampler numpy

Same model either way (app/ml/wastage_model.py). PyMC is not in the API image because it needs a C compiler and
about half a gigabyte; the NumPy Gibbs sampler draws from the same posterior. Run nightly (the API's clock does it)
and after seeding.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))       # so `python ml/wastage/fit_pymc.py` works

from app.db import SessionLocal  # noqa: E402
from app.domain import wastage  # noqa: E402


def pymc_posterior(d) -> dict:
    import numpy as np
    import pymc as pm
    P, KP = d.n_proc, len(d.kp_proc)
    obs_proc = d.kp_proc[d.obs_kp]
    with pm.Model():
        mu = pm.Normal("mu", -3, 1, shape=P)
        tau = pm.HalfNormal("tau", 0.5, shape=P)
        sigma = pm.HalfNormal("sigma", 0.5, shape=P)
        z = pm.Normal("z", 0, 1, shape=KP)
        theta = pm.Deterministic("theta", mu[d.kp_proc] + z * tau[d.kp_proc])   # non-centred
        pm.Normal("y", theta[d.obs_kp], sigma[obs_proc], observed=d.y)
        idata = pm.sample(1000, tune=1000, chains=4, target_accept=0.9, progressbar=False)
    post = idata.posterior
    return {k: np.asarray(post[k]) for k in ("mu", "tau", "sigma", "theta")}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sampler", choices=["auto", "pymc", "numpy"], default="auto")
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    sampler = args.sampler
    if sampler == "auto":
        try:
            import pymc  # noqa: F401
            sampler = "pymc"
        except ImportError:
            sampler = "numpy"
    t0 = time.perf_counter()
    with SessionLocal() as session:
        post = None
        if sampler == "pymc":
            d, _ = wastage.build_data(wastage.observations(session))
            post = pymc_posterior(d)
        out = wastage.fit(session, sampler=sampler, seed=args.seed, posterior=post)
    out["seconds"] = round(time.perf_counter() - t0, 1)
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
