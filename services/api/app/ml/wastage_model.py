"""The hierarchical wastage model of build.md 5.5, sampled with NumPy.

    y = logit(loss / issued) for each return
    mu_p    ~ Normal(-3, 1)            per process
    tau_p   ~ HalfNormal(0.5)          spread of karigars within a process
    sigma_p ~ HalfNormal(0.5)          spread of returns for one karigar
    theta_kp ~ Normal(mu_p, tau_p)     per karigar x process
    y       ~ Normal(theta_kp, sigma_p)

build.md fits this with PyMC (ml/wastage/fit_pymc.py does when PyMC is installed). This file samples the same model
and priors with a Gibbs sampler: theta and mu have normal conditionals; tau and sigma are drawn with a slice
sampler on their logs. 4 chains, 1,000 tuning and 1,000 kept draws each, like the PyMC call. It needs no
compiler, which matters on a small disk.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

MU0, MU_SD, TAU_SCALE, SIGMA_SCALE = -3.0, 1.0, 0.5, 0.5


def logit(p):
    return np.log(p) - np.log1p(-p)


def expit(x):
    return 1.0 / (1.0 + np.exp(-x))


def to_y(loss_mg, issued_mg):
    """logit of the loss fraction, kept inside (0.05%, 99.95%) so a perfect or a lost return stays finite."""
    p = np.clip(np.asarray(loss_mg, float) / np.asarray(issued_mg, float), 0.0005, 0.9995)
    return logit(p)


@dataclass
class Data:
    y: np.ndarray          # one per return
    obs_kp: np.ndarray     # index of its karigar x process group
    kp_proc: np.ndarray    # process index of each group
    n_proc: int


def _slice_log_scale(logf, x0: float, rng: np.random.Generator, w: float = 0.5, m: int = 30) -> float:
    """One slice-sampling step (stepping out, shrinkage) for a scalar on the log scale."""
    y = logf(x0) - rng.exponential()
    lo = x0 - w * rng.random()
    hi = lo + w
    j = int(rng.random() * m)
    k = m - 1 - j
    while j > 0 and logf(lo) > y:
        lo -= w
        j -= 1
    while k > 0 and logf(hi) > y:
        hi += w
        k -= 1
    while True:
        x1 = lo + (hi - lo) * rng.random()
        if logf(x1) > y:
            return x1
        if x1 < x0:
            lo = x1
        else:
            hi = x1


def _half_normal_scale_logpost(n: int, ss: float, scale: float):
    """log p(log s | residuals) for s ~ HalfNormal(scale) with n normal residuals summing ss in squares."""
    def f(ls: float) -> float:
        s2 = np.exp(2 * ls)
        return -n * ls - ss / (2 * s2) - s2 / (2 * scale * scale) + ls     # + ls: Jacobian of the log
    return f


def gibbs(d: Data, *, chains: int = 4, tune: int = 1000, draws: int = 1000, seed: int = 0) -> dict:
    K, P = len(d.kp_proc), d.n_proc
    n_kp = np.bincount(d.obs_kp, minlength=K)
    sum_y = np.bincount(d.obs_kp, weights=d.y, minlength=K)
    obs_proc = d.kp_proc[d.obs_kp]
    out = {"mu": np.empty((chains, draws, P)), "tau": np.empty((chains, draws, P)),
           "sigma": np.empty((chains, draws, P)), "theta": np.empty((chains, draws, K))}
    for c in range(chains):
        rng = np.random.default_rng(seed + 7919 * c)
        mu = rng.normal(MU0, 0.5, P)
        tau = np.full(P, 0.3) * rng.uniform(0.7, 1.3, P)
        sigma = np.full(P, 0.3) * rng.uniform(0.7, 1.3, P)
        theta = mu[d.kp_proc] + rng.normal(0, 0.1, K)
        for it in range(tune + draws):
            # theta_kp | mu, tau, sigma, y : normal
            s2, t2 = sigma[d.kp_proc] ** 2, tau[d.kp_proc] ** 2
            prec = n_kp / s2 + 1 / t2
            mean = (sum_y / s2 + mu[d.kp_proc] / t2) / prec
            theta = mean + rng.standard_normal(K) / np.sqrt(prec)
            for p in range(P):
                tp = theta[d.kp_proc == p]
                # mu_p | theta, tau : normal
                prec_mu = len(tp) / tau[p] ** 2 + 1 / MU_SD ** 2
                m_mu = (tp.sum() / tau[p] ** 2 + MU0 / MU_SD ** 2) / prec_mu
                mu[p] = m_mu + rng.standard_normal() / np.sqrt(prec_mu)
                # tau_p, sigma_p : slice sampler on the log scale
                ss_t = float(((tp - mu[p]) ** 2).sum())
                tau[p] = np.exp(_slice_log_scale(_half_normal_scale_logpost(len(tp), ss_t, TAU_SCALE),
                                                 np.log(tau[p]), rng))
                r = d.y[obs_proc == p] - theta[d.obs_kp[obs_proc == p]]
                sigma[p] = np.exp(_slice_log_scale(_half_normal_scale_logpost(len(r), float((r ** 2).sum()),
                                                                              SIGMA_SCALE), np.log(sigma[p]), rng))
            if it >= tune:
                i = it - tune
                out["mu"][c, i], out["tau"][c, i], out["sigma"][c, i], out["theta"][c, i] = mu, tau, sigma, theta
    return out


def rhat(x: np.ndarray) -> float:
    """Split R-hat of one scalar (chains x draws)."""
    c, n = x.shape
    h = n // 2
    s = np.concatenate([x[:, :h], x[:, h:2 * h]])
    m, n2 = s.shape[0], s.shape[1]
    w = s.var(axis=1, ddof=1).mean()
    b = n2 * s.mean(axis=1).var(ddof=1)
    var = (n2 - 1) / n2 * w + b / n2
    return float(np.sqrt(var / w)) if w > 0 else 1.0


def summarise(post: dict, d: Data, seed: int = 1) -> dict:
    """Per group and per process: posterior mean and variance of the logit rate, sigma, and the 5th/50th/95th
    percentiles of the posterior predictive for one more return, as parts per thousand."""
    rng = np.random.default_rng(seed)
    flat = {k: v.reshape(-1, v.shape[-1]) for k, v in post.items()}
    S = flat["mu"].shape[0]
    sig_kp = flat["sigma"][:, d.kp_proc]
    pred = expit(flat["theta"] + sig_kp * rng.standard_normal(flat["theta"].shape))
    q = np.percentile(pred, [5, 50, 95], axis=0)
    groups = [{"mu_logit": float(flat["theta"][:, k].mean()), "var_logit": float(flat["theta"][:, k].var()),
               "sigma_logit": float(flat["sigma"][:, d.kp_proc[k]].mean()),
               "n": int((d.obs_kp == k).sum()),
               "p05_ppt": int(round(1000 * q[0, k])), "p50_ppt": int(round(1000 * q[1, k])),
               "p95_ppt": int(round(1000 * q[2, k]))} for k in range(len(d.kp_proc))]
    new = flat["mu"] + flat["tau"] * rng.standard_normal((S, d.n_proc))          # a karigar with no history
    pred_new = expit(new + flat["sigma"] * rng.standard_normal((S, d.n_proc)))
    qn = np.percentile(pred_new, [5, 50, 95], axis=0)
    procs = [{"mu_logit": float(flat["mu"][:, p].mean()),
              "var_logit": float((flat["tau"][:, p] ** 2).mean() + flat["mu"][:, p].var()),
              "sigma_logit": float(flat["sigma"][:, p].mean()),
              "n": int((d.kp_proc[d.obs_kp] == p).sum()),
              "p05_ppt": int(round(1000 * qn[0, p])), "p50_ppt": int(round(1000 * qn[1, p])),
              "p95_ppt": int(round(1000 * qn[2, p]))} for p in range(d.n_proc)]
    diag = {f"{k}[{p}]": round(rhat(post[k][:, :, p]), 3) for k in ("mu", "tau", "sigma") for p in range(d.n_proc)}
    return {"groups": groups, "processes": procs, "rhat": diag}
