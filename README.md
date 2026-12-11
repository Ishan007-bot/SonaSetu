# SonaSetu

Every gram of gold in jewellery job-work, accounted for. Team Clarity · Tech4Bharat 2026 · PS 2.2.

What we build and why: `../plan.md`. How we build it: `../build.md`.

## Status

| Milestone | State |
|---|---|
| M1 Repo, compose, DB, units, ledger + verify + tamper | Done |
| M2 Orders, terms, mass balance, hero order seed | Done |
| M3 onward | Not started |

## Run it

```bash
cp .env.example .env              # then fill in secrets; set ADMIN_KEY to enable the tamper demo
docker compose up -d --build db api
docker compose exec api alembic upgrade head
docker compose exec api pytest -q            # all tests
docker compose exec api pytest -q -k ledger  # M1 acceptance
docker compose exec api python -m data.synth.generate --seed 42   # seeds hero order A-1042
curl http://localhost:8000/api/orders/A-1042                       # M2 acceptance: wastage_ppt 65
```

API: http://localhost:8000/docs

## M1 endpoints

| Method | Path | What |
|---|---|---|
| GET | `/api/health` | liveness |
| GET | `/api/ledger/{shop_id}/entries` | the shop's chain, in order |
| GET | `/api/ledger/{shop_id}/verify` | `{ok, head, count}` or `{ok: false, broken_at_seq}` |
| POST | `/api/control-room/tamper` | demo only, `X-Admin-Key`; quietly edits one entry's weight |
| POST | `/api/control-room/restore` | demo only; recovers the original weight from the stored hash |

## M2 endpoints

| Method | Path | What |
|---|---|---|
| POST | `/api/orders` | create (code auto-numbered A-1001… if omitted; due date must not be after the occasion) |
| GET | `/api/orders?shop_id&karigar_id&status` | list |
| GET | `/api/orders/{code}` | order + agreed terms + mass balance + entry count |
| GET | `/api/orders/{code}/balance` | mass balance in fine mg; `wastage_ppt` 65 = 6.5% |
| POST | `/api/orders/{code}/status` | lifecycle change; illegal jumps return 409 |
| PUT | `/api/terms` | create or replace terms for shop + karigar + process |
| GET | `/api/terms?shop_id&karigar_id&process` | list terms |

Processes: `casting`, `filigree`, `stone_setting`, `chain`. Seeded rows carry `synthetic: true`.

## Rules the code enforces

- Gold is integer milligrams; purity is parts per thousand; fine = gross × purity ÷ 1000, half-even.
- `ledger_entries` is append-only (Postgres rules turn UPDATE/DELETE into no-ops).
- Each shop has its own SHA-256 hash chain; appends are serialised per shop with an advisory lock.
