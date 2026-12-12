# SonaSetu

Every gram of gold in jewellery job-work, accounted for. Team Clarity · Tech4Bharat 2026 · PS 2.2.

What we build and why: `../plan.md`. How we build it: `../build.md`.

## Status

| Milestone | State |
|---|---|
| M1 Repo, compose, DB, units, ledger + verify + tamper | Done |
| M2 Orders, terms, mass balance, hero order seed | Done |
| M3 Scale reader A + B + agreement, weigh-in API, manual path | Done (synthetic photos; real photos pending) |
| M4 onward | Not started |

## Run it

```bash
cp .env.example .env              # then fill in secrets; set ADMIN_KEY to enable the tamper demo
docker compose up -d --build db api
docker compose exec api alembic upgrade head
docker compose exec api pytest -q            # all tests
docker compose exec api pytest -q -k ledger  # M1 acceptance
docker compose exec api python -m data.synth.generate --seed 42   # seeds hero order A-1042
curl http://localhost:8000/api/orders/A-1042                       # M2 acceptance: wastage_ppt 65

# M3 scale reader
docker compose exec api python -m ml.scale_ocr.train_7seg          # trains the digit CNN (~10 min, CPU)
docker compose exec api python -m ml.scale_ocr.make_eval_set       # 100 synthetic photos
docker compose exec api python -m ml.eval.eval_scale --show-errors # metrics -> ml/eval/results.json
docker compose exec api python -m ml.scale_ocr.check_segmentation --n 300   # digit-cutting diagnostic
```

Run module scripts with `python -m` from `/srv` (the default working directory).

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

## M3 endpoints

| Method | Path | What |
|---|---|---|
| POST | `/api/weighins/read` | multipart `photo` (+ optional `box_x/y/w/h` guide box, `device_id`, `captured_at`) → `{photo_id, reading_g, reader_a, reader_b, agreed, confidence, crop_url, needs_manual}` |
| GET | `/api/weighins/photos/{id}/crop` | the cropped display the readers saw |
| POST | `/api/weighins/photos/{id}/confirm` | `{reading_g}` typed or confirmed by the user; sets `manual_override` when it differs or the readers did not agree |

**How a reading works** (`app/ml/scale_reader.py`, build.md §6.1): crop the guide box → grayscale → CLAHE → deskew.
Reader A cuts the display into digit cells and classifies each with a 44k-parameter CNN (`app/ml/models/sevenseg.*`).
Reader B is PaddleOCR text recognition on three views of the same crop. A reading is accepted only when A's
reading matches `^\d{1,4}\.\d{2,3}$` and B read exactly the same string; otherwise the user types it.

**Real photos.** Put them in `data/collected/scale/` with a `labels.csv`
(`path,reading,scale_model,box_x,box_y,box_w,box_h`). Training adds them automatically; evaluate with
`python -m ml.eval.eval_scale --set data/collected/scale --split test` (split by scale model, 70/15/15).

## Rules the code enforces

- Gold is integer milligrams; purity is parts per thousand; fine = gross × purity ÷ 1000, half-even.
- `ledger_entries` is append-only (Postgres rules turn UPDATE/DELETE into no-ops).
- Each shop has its own SHA-256 hash chain; appends are serialised per shop with an advisory lock.
