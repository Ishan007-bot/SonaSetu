"""Agent evaluation (build.md 11; plan.md 9): simulated orders with injected failures, end to end, no human rescue.

Each order runs through the real API (in-process, against its own database `sonasetu_eval`) with the event ->
agent wiring on, so every ledger event reaches the Order Agent exactly as in the app. Only the two people are
simulated: the jeweller (issue, receive the return) and the karigar (voice-note replies, typed as text). Scenarios:

    clean      issue -> karigar "yes" -> return
    no_reply   issue -> silence -> the follow-up falls due -> the agent's reminder -> "yes" -> return
    delay      issue -> "yes" -> "3 more days" -> the jeweller is told -> return
    mismatch   issue -> karigar says a different weight -> read back -> "yes" -> dispute logged, jeweller told -> return
    ocr_fail   the scale photo cannot be read -> typed reading -> issue -> "yes" -> return

An order closes without rescue when every check for its scenario holds: challans out and back, the karigar's answer
recorded, the reminder / jeweller note / dispute where the scenario calls for it, every agent run finished, and the
settlement put up for approval by the agent. Nobody outside the two simulated people touches anything.

    python -m ml.eval.eval_agent --n 200                 # rule-based agents (no Lyzr calls), all 200
    python -m ml.eval.eval_agent --mode live --n 10      # real Lyzr agents on a sample (costs credits; recorded)
    python -m ml.eval.eval_agent --mode replay --n 10    # the recorded live answers again, free
Writes results.json["agent"][mode].
"""
from __future__ import annotations

import argparse
import io
import json
import random
import statistics
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

RESULTS = Path("ml/eval/results.json")
SCENARIOS = ["clean", "no_reply", "delay", "mismatch", "ocr_fail"]
LANG_TEXT = {
    "bn": {"yes": "হ্যাঁ", "delay": "আরও তিন দিন লাগবে", "weight": "{g} গ্রাম পেয়েছি"},
    "hi": {"yes": "हाँ", "delay": "तीन दिन और लगेंगे", "weight": "{g} ग्राम मिला"},
    "kn": {"yes": "ಹೌದು", "delay": "ಇನ್ನೂ ಮೂರು ದಿನ ಬೇಕು", "weight": "{g} ಗ್ರಾಂ ಸಿಕ್ಕಿತು"},
}


def _db(url: str):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url
    from sqlalchemy.orm import sessionmaker
    u = make_url(url)
    admin = create_engine(u.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f'DROP DATABASE IF EXISTS "{u.database}" WITH (FORCE)'))
        c.execute(text(f'CREATE DATABASE "{u.database}"'))
    admin.dispose()
    cfg = Config("alembic.ini")
    cfg.set_main_option("script_location", "alembic")
    cfg.attributes["url"] = url
    command.upgrade(cfg, "head")
    eng = create_engine(url)
    return sessionmaker(bind=eng, expire_on_commit=False)


def _seed(Session) -> dict:
    from app.models import Karigar, Shop, Terms, User
    with Session() as s:
        shop = Shop(id=uuid.uuid4(), name="Eval Jewellers (synthetic)", state_code="29", synthetic=True)
        s.add(shop)
        ks = []
        for i, (name, lang) in enumerate([("Eval Karigar Bn", "bn"), ("Eval Karigar Hi", "hi"), ("Eval Karigar Kn", "kn"),
                                          ("Eval Karigar Bn2", "bn"), ("Eval Karigar Hi2", "hi")]):
            u = User(id=uuid.uuid4(), role="karigar", name=name, language=lang, phone=f"90000000{i:02d}")
            s.add(u)
            s.flush()
            k = Karigar(id=uuid.uuid4(), user_id=u.id, skills=["filigree", "casting"], languages=[lang],
                        workshop_address="Eval workshop (synthetic)")
            s.add(k)
            s.flush()
            for proc, rate, allow in (("filigree", 35000, 40), ("casting", 28000, 25)):
                s.add(Terms(id=uuid.uuid4(), shop_id=shop.id, karigar_id=k.id, process=proc, wastage_allowance_ppt=allow,
                            labour_rate_paise_per_g=rate, sweepings_owner="karigar", synthetic=True))
            ks.append({"id": str(k.id), "lang": lang})
        s.commit()
        return {"shop_id": str(shop.id), "karigars": ks}


def _unreadable_png() -> bytes:
    import cv2
    import numpy as np
    img = np.full((480, 640, 3), 128, np.uint8)
    img += np.random.default_rng(1).integers(0, 40, img.shape, dtype=np.uint8)
    return cv2.imencode(".png", img)[1].tobytes()


def _fire_followups(Session, order_id: str) -> int:
    from sqlalchemy import update

    from app.agents import order_agent, runner
    from app.models import Followup
    with Session() as s:
        s.execute(update(Followup).where(Followup.order_id == uuid.UUID(order_id), Followup.done.is_(False))
                  .values(due_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
        s.commit()
        due = order_agent.due_followups(s)
    for _fid, oid in due:
        runner.submit("followup.due", str(oid))
    return len(due)


def _checks(Session, order_id: str, scenario: str, reminders_fired: int) -> dict:
    from sqlalchemy import func, select

    from app.models import AgentRun, Challan, Confirmation, LedgerEntry, Message, Order, Settlement
    oid = uuid.UUID(order_id)
    with Session() as s:
        o = s.get(Order, oid)
        issue = s.scalar(select(LedgerEntry).where(LedgerEntry.order_id == oid, LedgerEntry.kind == "ISSUE"))
        conf = s.scalars(select(Confirmation).where(Confirmation.ledger_entry_id == issue.id)).all() if issue else []
        dirs = {c.direction for c in s.scalars(select(Challan).join(LedgerEntry, Challan.ledger_entry_id == LedgerEntry.id)
                                                .where(LedgerEntry.order_id == oid))}
        tpl_k = [m.template for m in s.scalars(select(Message).where(Message.order_id == oid, Message.to_party == "karigar"))]
        tpl_j = [m.template for m in s.scalars(select(Message).where(Message.order_id == oid, Message.to_party == "jeweller"))]
        runs = s.scalars(select(AgentRun).where(AgentRun.order_id == oid)).all()
        settle = s.scalar(select(Settlement).where(Settlement.order_id == oid, Settlement.status != "rejected"))
        c = {
            "challans_out_and_back": {"out", "back"} <= dirs,
            "karigar_answer_recorded": any(x.status in ("confirmed", "disputed") for x in conf),
            "issue_notice_sent": "issue_notice" in tpl_k,
            "piece_back": o.status in ("returned", "reconciled", "settled"),
            "agent_runs_finished": bool(runs) and all(r.status == "done" for r in runs),
            "settlement_proposed_by_agent": settle is not None and settle.drafted_by == "order_agent"
                                            and settle.status == "pending_approval",
        }
        if scenario == "no_reply":
            c["followup_fired"] = reminders_fired > 0
            c["reminder_sent"] = "confirm_reminder" in tpl_k
        if scenario == "delay":
            c["jeweller_told_of_delay"] = any(t.startswith("jeweller_delay") for t in tpl_j)
        if scenario == "mismatch":
            c["dispute_logged"] = any(x.status == "disputed" for x in conf)
            c["jeweller_told_of_dispute"] = "jeweller_dispute" in tpl_j
        order_runs = [r for r in runs if r.agent == "order"]
        from app.models import AgentStep
        tool_calls = s.scalar(select(func.count()).select_from(AgentStep).where(
            AgentStep.run_id.in_([r.id for r in order_runs]), AgentStep.tool.notlike("%.%"),
            AgentStep.tool != "guard")) if order_runs else 0
        meta = {"agent_runs": len(runs), "order_agent_runs": len(order_runs), "tool_calls": tool_calls,
                "guard_filled": sum(len((r.output or {}).get("guard_filled") or []) for r in order_runs),
                "modes": sorted({r.mode for r in runs if r.mode}),
                "latency_ms": [r.latency_ms for r in runs if r.latency_ms is not None]}
    return {"checks": c, **meta}


def run_order(api, Session, seed: dict, i: int, scenario: str, rng: random.Random) -> dict:
    k = seed["karigars"][i % len(seed["karigars"])]
    say = LANG_TEXT[k["lang"]]
    process = rng.choice(["filigree", "casting"])
    due = (date.today() + timedelta(days=rng.randint(4, 12))).isoformat()
    t0 = time.perf_counter()
    o = api.post("/api/orders", json={"shop_id": seed["shop_id"], "karigar_id": k["id"], "process": process,
                                      "design": f"eval {scenario} {i}", "pieces": 1, "due_date": due}).json()
    code = o["code"]
    gross = rng.randrange(8000, 30000, 5)
    photo_id = None
    if scenario == "ocr_fail":
        r = api.post("/api/weighins/read", files={"photo": ("scale.png", io.BytesIO(_unreadable_png()), "image/png")}).json()
        assert r["needs_manual"], "an unreadable photo was read"
        api.post(f"/api/weighins/photos/{r['photo_id']}/confirm", json={"reading_g": f"{gross / 1000:.3f}"})
        photo_id = r["photo_id"]
    r = api.post(f"/api/orders/{code}/issue", json={"client_uuid": str(uuid.uuid4()), "client_created_at": datetime.now(timezone.utc).isoformat(),
                                                   "gross_mg": gross, "purity_ppt": 916, "photo_id": photo_id,
                                                   "qr_token_seen": o.get("qr_token")})
    assert r.status_code < 300, r.text
    inbound = lambda text: api.post(f"/api/karigar-sim/{k['id']}/inbound", data={"text": text, "lang": k["lang"]}).json()  # noqa: E731
    fired = 0
    if scenario == "no_reply":
        fired = _fire_followups(Session, o["id"])
        inbound(say["yes"])
    elif scenario == "mismatch":
        inbound(say["weight"].format(g=f"{(gross - rng.randrange(200, 900, 10)) / 1000:.2f}"))
        inbound(say["yes"])
    else:
        inbound(say["yes"])
    if scenario == "delay":
        inbound(say["delay"])
    loss = rng.uniform(0.02, 0.07) if process == "filigree" else rng.uniform(0.01, 0.03)
    scrap = int(gross * loss * 0.3)
    piece = int(gross * (1 - loss)) - scrap
    r = api.post(f"/api/orders/{code}/return", json={"client_uuid": str(uuid.uuid4()), "client_created_at": datetime.now(timezone.utc).isoformat(),
                                                    "piece": {"gross_mg": piece, "purity_ppt": 916},
                                                    "scrap": {"gross_mg": scrap, "purity_ppt": 916}})
    assert r.status_code < 300, r.text
    out = _checks(Session, o["id"], scenario, fired)
    out.update({"code": code, "scenario": scenario, "lang": k["lang"], "ms": int((time.perf_counter() - t0) * 1000),
                "closed": all(out["checks"].values())})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--mode", choices=["fallback", "live", "replay"], default="fallback")
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--smoke", action="store_true",
                    help="after a deploy (build.md 14): one order per scenario in the server's own mode; "
                         "results.json is not touched; exits 1 unless every order closes")
    args = ap.parse_args()
    if args.smoke:
        args.n = len(SCENARIOS)

    from sqlalchemy.engine import make_url

    from app.config import settings
    if args.smoke:
        pass                                        # whatever DEMO_SAFE_MODE and the key say on this server
    elif args.mode == "fallback":
        settings.LYZR_API_KEY = ""                  # every agent answers from its rule-based fallback
    if not args.smoke:
        settings.DEMO_SAFE_MODE = "replay" if args.mode == "replay" else "auto"
    url = make_url(settings.DATABASE_URL).set(database="sonasetu_eval").render_as_string(hide_password=False)
    Session = _db(url)
    seed = _seed(Session)

    from fastapi.testclient import TestClient

    from app.agents import runner
    from app.db import get_session
    from app.main import app

    def override():
        with Session() as s:
            yield s
    app.dependency_overrides[get_session] = override
    runner.subscribe_only()
    runner.configure(Session, sync=True, enabled=True)
    api = TestClient(app)

    rng = random.Random(args.seed)
    plan = [SCENARIOS[i % len(SCENARIOS)] for i in range(args.n)]
    rng.shuffle(plan)
    rows, errors = [], []
    t0 = time.perf_counter()
    for i, sc in enumerate(plan):
        try:
            rows.append(run_order(api, Session, seed, i, sc, rng))
        except Exception as e:  # noqa: BLE001 - an order that crashes did not close
            errors.append({"i": i, "scenario": sc, "error": f"{type(e).__name__}: {str(e)[:200]}"})
            rows.append({"scenario": sc, "closed": False, "checks": {"no_crash": False}, "agent_runs": 0,
                         "order_agent_runs": 0, "tool_calls": 0, "guard_filled": 0, "modes": [], "latency_ms": [], "ms": 0})
        if (i + 1) % 20 == 0:
            print(f"  {i + 1}/{args.n} orders, closed so far {sum(r['closed'] for r in rows)}")

    lat = sorted(x for r in rows for x in r["latency_ms"])
    by = {sc: {"n": sum(r["scenario"] == sc for r in rows), "closed": sum(r["closed"] for r in rows if r["scenario"] == sc)}
          for sc in SCENARIOS}
    failed_checks: dict[str, int] = {}
    for r in rows:
        for name, ok in r["checks"].items():
            if not ok:
                failed_checks[name] = failed_checks.get(name, 0) + 1
    modes: dict[str, int] = {}
    for r in rows:
        for m in r["modes"]:
            modes[m] = modes.get(m, 0) + 1
    closure = round(sum(r["closed"] for r in rows) / len(rows), 3)
    out = {
        "set": "synthetic (simulated jeweller and karigar, injected failures)", "mode": args.mode, "n": len(rows),
        "closure_without_rescue": closure, "target": 0.9, "accept": closure >= 0.9, "by_scenario": by,
        "failed_checks": failed_checks, "errors": errors[:10],
        "median_tool_calls_per_order": statistics.median(r["tool_calls"] for r in rows),
        "agent_runs_per_order": round(sum(r["agent_runs"] for r in rows) / len(rows), 2),
        "agent_runs_total": sum(r["agent_runs"] for r in rows), "orders_with_mode": modes,
        "orders_where_code_guard_filled_a_step": sum(r["guard_filled"] > 0 for r in rows),
        "p95_agent_latency_ms": lat[int(0.95 * (len(lat) - 1))] if lat else None,
        "minutes": round((time.perf_counter() - t0) / 60, 1),
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    if args.smoke:
        print(f"smoke: {sum(r['closed'] for r in rows)}/{len(rows)} closed", by, failed_checks or "", errors[:3] or "")
        raise SystemExit(0 if all(r["closed"] for r in rows) else 1)
    res = json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.exists() else {}
    res.setdefault("agent", {})[args.mode] = out
    RESULTS.write_text(json.dumps(res, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "errors"}, ensure_ascii=False, indent=1))
    for e in errors[:5]:
        print("  error:", e)


if __name__ == "__main__":
    main()
