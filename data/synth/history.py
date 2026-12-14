"""Six months of job-work history (build.md 10; M9). Invented shops, karigars and orders; every row synthetic.

- 10 shops: the demo shop (Swarnarekha, A-1042) plus 9 here. The history goes into the 9, so the demo shop keeps
  only its demo orders on screen; its karigars' histories (the hero karigar included) sit in the other shops,
  as karigars work for 1-4 shops.
- 50 karigars: the 4 already seeded + 46 here. Languages: 50% Bengali, 25% Kannada, 15% Hindi, 10% Tamil.
- 4 processes. True loss rate per karigar x process: logit ~ Normal(mu_p, 0.35), mu_p set so medians sit at
  2.2% (casting), 5.2% (filigree), 2.5% (stone setting), 3.2% (chain): inside the 2-6% of published wastage
  charges. Each return then varies around its karigar's rate (logit sd 0.15; our assumption, revisit in the pilot).
- About 1,800 orders over 6 months. 15% slip past their due date. 10% are planted over-loss (1.5-3x the karigar's
  rate) and labelled in data/synth/labels/wastage_returns.csv for the eval (ml/eval/eval_wastage.py).
- The hero karigar's filigree rate is set near 5.5%, so A-1042 (6.5%) sits inside his usual range but above the
  agreed 4% allowance: a terms question, as the deck tells it.

Idempotent: does nothing if the first history shop exists. Dust and refiner lots are added with M10.
"""
from __future__ import annotations

import csv
import hashlib
import math
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
from sqlalchemy.orm import Session

from app.domain import ledger
from app.domain.units import fine_mg
from app.models import Karigar, Order, Shop, Terms, User
from data.synth import drafts, hero

LABELS = Path("data/synth/labels/wastage_returns.csv")
START, END = date(2026, 6, 14), date(2026, 12, 4)
PROCESSES = ("casting", "filigree", "stone_setting", "chain")
MEDIAN_PPT = {"casting": 22, "filigree": 52, "stone_setting": 25, "chain": 32}
ALLOWANCE_PPT = {"casting": (18, 26), "filigree": (40, 55), "stone_setting": (18, 28), "chain": (25, 35)}
LABOUR_PAISE = {"casting": (24000, 32000), "filigree": (32000, 42000), "stone_setting": (38000, 48000),
                "chain": (26000, 34000)}
GROSS_G = {"casting": (12, 60), "filigree": (8, 32), "stone_setting": (3, 15), "chain": (10, 45)}
DESIGNS = {"casting": ["Temple bangle", "Kada", "Cast ring set", "Coin pendant"],
           "filigree": ["Filigree jhumka", "Filigree choker", "Bridal haar", "Filigree earring pair"],
           "stone_setting": ["Ruby pendant", "Emerald ring", "Kempu studs", "Navaratna ring"],
           "chain": ["Rope chain", "Box chain", "Mangalsutra chain", "Anklet pair"]}
SHOPS = [("Lakshmi Gold House", "Balepet"), ("Sri Vasavi Jewellers", "Chickpet"), ("Navarathna Bullion & Jewels", "Avenue Road"),
         ("Kanaka Jewellery Works", "Nagarthpet"), ("Annapurna Jewellers", "Cottonpet"), ("Bhagya Gold Palace", "Sultanpet"),
         ("Sapthagiri Jewellers", "Malleswaram"), ("Gowri Shankar Jewels", "Basavanagudi"), ("Mysore Kundan Arts", "Jayanagar")]
NAMES = {
    "bn": (["Prosenjit", "Tapas", "Biswajit", "Sujoy", "Dipankar", "Manas", "Goutam", "Pradip", "Sukanta", "Arup",
            "Debasish", "Shyamal", "Kartik", "Nirmal", "Bapi", "Tarun", "Uttam", "Sanjib", "Amal", "Haradhan", "Mithun",
            "Rajib", "Swapan"], ["Das", "Pal", "Mondal", "Sarkar", "Ghosh", "Saha", "Karmakar", "Dey", "Roy", "Bera",
                                 "Adak", "Manna"]),
    "kn": (["Manjunath", "Ramesh", "Shivakumar", "Nagaraj", "Prakash", "Suresh", "Girish", "Mahesh", "Chandrashekar",
            "Shankar", "Vasanth", "Raghu"], ["Achar", "Acharya", "Shetty", "Gowda", "Rao", "Bhat"]),
    "hi": (["Rajesh", "Sunil", "Pawan", "Vikas", "Arvind", "Deepak", "Salim"], ["Soni", "Verma", "Sharma", "Khan",
                                                                               "Kumar", "Yadav"]),
    "ta": (["Murugan", "Senthil", "Karthik", "Selvam"], ["Achari", "Pillai", "Kumar", "Asari"]),
}
WORKSHOPS = ["Nagarthpet", "Chickpet", "Balepet", "Cottonpet", "Akkipet", "Sultanpet", "Kumbarpet"]


def _id(name: str) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, f"sonasetu/synthetic/history/{name}")


def _ts(d: date, rng: np.random.Generator) -> datetime:
    return datetime(d.year, d.month, d.day, int(rng.integers(10, 19)), int(rng.integers(0, 60)), tzinfo=hero.IST)


def _gross_for_fine(fine: int, purity: int) -> int:
    g = round(fine * 1000 / purity)
    for cand in (g, g - 1, g + 1):
        if fine_mg(cand, purity) == fine:
            return cand
    return g


def seed_history(session: Session, seed: int = 42) -> dict | None:
    if session.get(Shop, _id("shop-1")) is not None:
        return None
    rng = np.random.default_rng(seed)

    shops = []
    for i, (name, area) in enumerate(SHOPS, start=1):
        sid = _id(f"shop-{i}")
        session.add(Shop(id=sid, name=f"{name} (demo)", address=f"{area}, Bengaluru (synthetic)", state_code="29",
                         language="kn", synthetic=True))
        session.add(User(id=_id(f"jeweller-{i}"), shop_id=sid, role="jeweller", name=f"Owner of {name} (demo)",
                         language="kn", synthetic=True))
        shops.append(sid)
    session.flush()

    # 50 karigars: the 4 seeded ones, then 46 new
    karigars: list[dict] = [
        {"id": hero.KARIGAR_ID, "lang": "bn", "skills": ["filigree", "casting"]},
        {"id": drafts._id("karigar-2"), "lang": "bn", "skills": ["casting", "chain"]},
        {"id": drafts._id("karigar-3"), "lang": "hi", "skills": ["stone_setting"]},
        {"id": drafts._id("karigar-4"), "lang": "kn", "skills": ["chain", "filigree"]},
    ]
    langs = ["bn"] * 23 + ["kn"] * 12 + ["hi"] * 7 + ["ta"] * 4
    rng.shuffle(langs)
    used = set()
    for j, lang in enumerate(langs, start=5):
        first, last = NAMES[lang]
        while True:
            name = f"{first[rng.integers(len(first))]} {last[rng.integers(len(last))]}"
            if name not in used:
                used.add(name)
                break
        n_sk = 1 if rng.random() < 0.55 else 2
        skills = list(rng.choice(PROCESSES, size=n_sk, replace=False, p=[0.3, 0.3, 0.2, 0.2]))
        langs_k = [lang] + (["hi"] if lang in ("bn", "ta") and rng.random() < 0.5 else [])
        kid = _id(f"karigar-{j}")
        session.add(User(id=_id(f"karigar-{j}-user"), role="karigar", name=f"{name} (demo)", language=lang,
                         synthetic=True))
        session.flush()
        session.add(Karigar(id=kid, user_id=_id(f"karigar-{j}-user"), skills=skills, languages=langs_k,
                            workshop_address=f"{WORKSHOPS[rng.integers(len(WORKSHOPS))]}, Bengaluru (synthetic)",
                            synthetic=True))
        karigars.append({"id": kid, "lang": lang, "skills": skills})
    session.flush()

    # true rates, shops each karigar works for, terms per shop x karigar x process
    mu = {p: math.log(MEDIAN_PPT[p] / (1000 - MEDIAN_PPT[p])) for p in PROCESSES}
    for k in karigars:
        k["theta"] = {p: mu[p] + rng.normal(0, 0.35) for p in k["skills"]}
        k["shops"] = list(rng.choice(len(shops), size=int(rng.integers(1, 5)), replace=False))
    karigars[0]["theta"]["filigree"] = math.log(55 / 945)          # hero: A-1042's 6.5% sits inside his range
    terms_rows = 0
    for k in karigars:
        for si in k["shops"]:
            for p in k["skills"]:
                owner = rng.choice(["karigar", "jeweller", "split"], p=[0.5, 0.35, 0.15])
                session.add(Terms(id=_id(f"terms-{si}-{k['id']}-{p}"), shop_id=shops[si], karigar_id=k["id"],
                                  process=p, wastage_allowance_ppt=int(rng.integers(*ALLOWANCE_PPT[p])),
                                  labour_rate_paise_per_g=int(rng.integers(*LABOUR_PAISE[p]) // 500 * 500),
                                  sweepings_owner=str(owner),
                                  sweepings_split_karigar_pct=int(rng.integers(30, 61)) if owner == "split" else None,
                                  agreed_at=_ts(START - timedelta(days=int(rng.integers(5, 60))), rng),
                                  synthetic=True))
                terms_rows += 1
    session.flush()

    # orders, shop by shop (one hash chain each)
    LABELS.parent.mkdir(parents=True, exist_ok=True)
    rows, n_orders, planted_n = [], 0, 0
    days = (END - START).days
    for si, sid in enumerate(shops):
        mine = [k for k in karigars if si in k["shops"]]
        n = int(rng.integers(185, 216))
        issue_days = sorted(int(rng.integers(0, days - 25)) for _ in range(n))
        events = []
        for no, d0 in enumerate(issue_days, start=1):
            k = mine[rng.integers(len(mine))]
            p = k["skills"][rng.integers(len(k["skills"]))]
            purity = 750 if (p == "stone_setting" and rng.random() < 0.5) else 916
            gross = int(rng.uniform(*GROSS_G[p]) * 1000)
            issued = fine_mg(gross, purity)
            rate = 1 / (1 + math.exp(-(k["theta"][p] + rng.normal(0, 0.15))))
            planted = rng.random() < 0.10
            if planted:
                rate = min(0.4, rate * rng.uniform(1.5, 3.0))
            loss = int(round(issued * rate))
            scrap = int(round(issued * rng.uniform(0.02, 0.06)))
            piece = issued - loss - scrap
            issue_d = START + timedelta(days=d0)
            planned = int(rng.integers(5, 22))
            due = issue_d + timedelta(days=planned)
            slipped = rng.random() < 0.15
            back_d = due + timedelta(days=int(rng.integers(1, 7))) if slipped else due - timedelta(days=int(rng.integers(0, 3)))
            back_d = min(back_d, END)
            code = f"S{si + 1:02d}-{no:04d}"
            oid = _id(f"order-{code}")
            session.add(Order(id=oid, code=code, shop_id=sid, karigar_id=k["id"], process=p,
                              design=DESIGNS[p][rng.integers(len(DESIGNS[p]))], pieces=int(rng.integers(1, 5)),
                              due_date=due, occasion_date=due + timedelta(days=int(rng.integers(1, 10))),
                              status="returned", synthetic=True,
                              qr_token=hashlib.sha256(f"sonasetu-history-{code}".encode()).hexdigest()[:16],
                              created_at=_ts(issue_d, rng) - timedelta(hours=2)))
            events.append((_ts(issue_d, rng), "ISSUE", oid, gross, purity))
            t_back = _ts(back_d, rng)
            events.append((t_back, "RETURN_SCRAP", oid, _gross_for_fine(scrap, purity), purity))
            events.append((t_back + timedelta(minutes=2), "RETURN_PIECE", oid, _gross_for_fine(piece, purity), purity))
            rows.append({"code": code, "shop": str(sid), "karigar_id": str(k["id"]), "process": p,
                         "issued_fine_mg": issued, "true_rate_ppt": round(1000 / (1 + math.exp(-k["theta"][p]))),
                         "loss_ppt": round(1000 * loss / issued), "planted": int(planted),
                         "slipped": int(slipped), "returned_at": t_back.isoformat()})
            n_orders += 1
            planted_n += planted
        session.flush()
        for at, kind, oid, g, pur in sorted(events, key=lambda e: e[0]):
            ledger.append(session, sid, kind=kind, order_id=oid, gross_mg=g, purity_ppt=pur,
                          client_created_at=at, synthetic=True)
        session.commit()

    with LABELS.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: r["returned_at"]))
    return {"shops": len(shops) + 1, "karigars": len(karigars), "terms": terms_rows, "orders": n_orders,
            "planted": planted_n, "labels": str(LABELS)}
