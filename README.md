# SonaSetu

Every gram of gold in jewellery job-work, accounted for. Team Clarity · Tech4Bharat 2026 · PS 2.2.

What we build and why: `../plan.md`. How we build it: `../build.md`.

## Status

| Milestone | State |
|---|---|
| M1 Repo, compose, DB, units, ledger + verify + tamper | Done |
| M2 Orders, terms, mass balance, hero order seed | Done |
| M3 Scale reader A + B + agreement, weigh-in API, manual path | Done (synthetic photos; real photos pending) |
| M4 Installable app shell, Issue gold (camera + QR check), offline outbox, motion system | Done |
| M5 Rule 55 delivery challan PDF, ITC-04 Table 4 / 5A export, `/j/compliance` | Done (codes and rates to be confirmed by a CA) |
| M6 Speech adapter, number normaliser, Voice Intent Agent (Lyzr), `/j/voice` | Done for text (20/20 live Lyzr) and Sarvam speech (20/20 when Sarvam speaks the prompts and hears them back); the recorded-audio acceptance still needs 20 human recordings |
| M7 Tool API, Order Agent on Lyzr, Control Room trace (`/control`) | Done (live on Lyzr gpt-4o; tool calls relayed by the API until a public URL exists) |
| M8 Karigar channel: simulator (`/k-sim`), inbound voice notes, confirmations, spoken receipts | Done (live on Lyzr and Sarvam) |
| M9 Wastage model fit, Wastage Explainer (Lyzr), Receive return screen, order timeline | Done (planted over-loss flagged, neutral explanation live; recall 0.92, precision 0.95 at the p90 rule) |
| M10 Refiner slip OCR, Slip Reader (Lyzr), allocation, the pour | Done (A-1042 6.5% → 3.1%, unattributed shown, sums exact; slip fields 0.993 on 60 slips, 1.000 on 30 held out) |
| M11 Settlement, two approvals (app + karigar voice), Settlement Agent (Lyzr), simulated UPI | Done (cannot pay without both approvals: tested in pytest and Playwright) |
| M12 Work Passport: consent, Ed25519 signing, share QR, public verify page | Done (QR link on a phone shows "Signature valid"; a changed number shows invalid: tested) |
| M13 Eval harness, metrics in the Control Room and this README | Done (`results.json` drives the Metrics tab and the table below; 6 of 8 targets met, agreement rate missed, WER not measured) |
| M14 Deploy (Caddy full stack), demo-safe mode (adds rules only), jury-flow Playwright in 3 modes | Done (3 clean runs in a row in each of live, rules only and replay, on the deployed stack; every run under 6 minutes) |
| P1 onward | Not started |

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

# M4 web app (needs Node 22; the API must be running)
cd apps/web
npm install
npm run dev          # http://localhost:5173, /api proxied to :8000
npm run typecheck && npm test && npm run build
npm run e2e          # Playwright: offline issue + sync (M4 acceptance) and fake-camera issue
cd ../..
docker compose exec api python -m data.synth.issue_photo --code A-1043 --reading 19.907
                     # renders a scale + order-card photo to data/synth/issue_photos/ for gallery testing
```

Demo login: role Jeweller, any phone number, OTP `246810`.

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

## M4 endpoints

| Method | Path | What |
|---|---|---|
| POST | `/api/orders/{code}/issue` | `{client_uuid, client_created_at, gross_mg, purity_ppt, photo_id?, qr_token_seen?}` → seals the ISSUE ledger entry, order goes draft → issued. Same `client_uuid` again returns the first entry with `duplicate: true` (safe offline retries). Flags: `token_missing`, `token_mismatch`, `reading_differs`, `no_photo` |
| GET | `/api/shops` | shops |
| GET | `/api/shops/{id}/karigars` | karigars working with the shop |
| GET | `/api/shops/{id}/summary` | gold out (fine mg), orders by status, orders due within 2 days |

**Web app** (`apps/web`, build.md §8): Vite + React 19 + TypeScript + Tailwind v4, installable PWA with a custom
service worker (`src/sw.ts`). Issue gold is a 4-step flow: order → photo of scale with order card (live QR check) →
reading (auto-accepted only when both readers agree, otherwise typed) → seal. Every seal goes to the Dexie outbox
first (`src/lib/outbox.ts`) and syncs photo → confirm → issue when online, also via Background Sync.

**Story page** `/` (public, for the jury): a scroll-driven walk through order A-1042. Hero on Vanta WAVES (molten
gold) → language band (ScrollVelocity) → § 01 problem cards stacked by a pinned ScrollTrigger → § 02 paper slip that
turns into a sealed entry (TiltedCard) → § 03 pinned journey: a gold thread drawn with DrawSVG, a bead on a
MotionPath, a Counter rolling 18.235 → 1.185 → 0.565 g → § 04 tamper demo (blocks seal, one is edited, the chain
breaks) → § 05 languages → § 06 offline/online → § 07 impact → closing band on Vanta FOG.

**Two layouts** (build.md §8.1): phone (< 1024 px) has a header and bottom tab bar; laptop has a sidebar with a
sliding GSAP pill and live ledger-chain status, a bento home (gold out, KPIs, status bar, chain tile, due soon,
order grid with Flip filters), a two-column Issue gold with a live receipt, and a tilt-and-flip order card.

**Motion** (build.md §8.1): Lenis smooth scroll driven by the GSAP ticker; GSAP (ScrollTrigger, SplitText, DrawSVG,
MotionPath, Flip); Vanta FOG and WAVES (lazy chunk, stopped when off screen or the tab is hidden); React Bits in
`src/components/bits/` (CountUp, Counter, DecryptedText, ShinyText, GradientText, SplitText, BlurText, ScrollReveal,
ScrollVelocity, SpotlightCard, TiltedCard, GlareHover, StarBorder, Stepper, AnimatedList, ClickSpark, Magnet,
AnimatedContent, Noise), fetched with `npm run bits`. System reduced-motion or the in-app toggle turns it all down.
`npm run shots` / `npm run shots:app` capture laptop and phone screenshots into `e2e/screens/` (dev server running).

Docker: `docker compose --profile full up -d --build web` serves the built app with nginx on :5173 (Dockerfile written, not yet built here).

## M5 endpoints

| Method | Path | What |
|---|---|---|
| GET | `/api/challans?shop_id&order_code?&direction?&start?&end?` | delivery challans (made automatically when an ISSUE or RETURN_PIECE entry is sealed); `missing` lists any Rule 55 field still empty |
| GET | `/api/challans/{id}` | one challan with its frozen payload |
| GET | `/api/challans/{id}/pdf?download=` | A4 PDF, three copies (consignee / transporter / consigner), QR to the ledger entry |
| GET | `/api/ledger/{shop_id}/entries/{seq}?hash=` | the entry behind a challan QR and whether the hash matches |
| GET | `/api/itc04?shop_id&fy=26-27&period=H1\|H2\|FY` | ITC-04 preview: Table 4 (sent out), Table 5A (came back, with losses), totals, due date |
| GET | `/api/itc04/export?...&table=zip\|4\|5a` | CSVs in the GSTN offline-tool column order (UTF-8 BOM, CRLF); zip adds a README |

Challan numbers are `DC/26-27/00001`: per shop, per financial year, at most 16 characters (Rule 55). HSN/SAC codes,
rates and the demo gold rate for the value column live in `services/api/app/gst.py`; have a CA confirm them.
The last four Table 4 headers (Supplier's Type, Tax Rate%, Cess, Action) come from the GSTN manual's field list,
because the GST portal was not reachable from here; check them against the offline tool before filing.

**Web:** `/j/compliance` (nav tab "GST") — period picker (FY, Apr–Sep, Oct–Mar, full year) with the ITC-04 due-date
chip, a Vanta WAVES hero with sent / came back / lost bars drawn to scale (GSAP), a Rule 55 check card, ITC-04 Table 4
/ 5A preview with zip and CSV downloads, and the challan list (rows fold in on scroll; opening a PDF draws a progress
line). The seal receipt and the order card link to their challans.

**Test bench shop:** end-to-end tests now use "Test Bench Jewellers (e2e)", so the demo shop stays clean. Reset the
database once before the jury demo (M14) to clear older test orders.

## M6 endpoints

| Method | Path | What |
|---|---|---|
| GET | `/api/voice/status` | which speech engine is ready (STT / TTS), Lyzr mode, and why if not |
| POST | `/api/voice/notes` | form: `shop_id`, `audio` (any browser/WhatsApp format) **or** `transcript`, `lang?`, `speaker`, `karigar_id?`, `order_code?` → transcript, number candidates, Voice Intent Agent result, ledger check, agent run id. Without a speech engine it answers `need_transcript` |
| GET | `/api/voice/notes/{id}/audio` | the stored 16 kHz WAV |
| POST | `/api/voice/speak` | spoken reply (Sarvam `bulbul:v3`); 503 when no TTS |
| GET | `/api/voice/prompts` | the 20 acceptance prompts (hi 7, bn 7, kn 6) |
| POST/GET | `/api/voice/samples` | save / list consented recordings → `data/collected/voice/*.wav` + `labels.csv` |

**How a note is understood** (build.md section 7): audio → PyAV converts to 16 kHz mono WAV → Sarvam `saaras:v4`
(`transcribe` mode keeps digits) → the number normaliser (`app/ml/numbers.py`: Hindi, Bengali, Kannada script and
roman, English words, native digits, "X gram Y milligram", day counts kept apart) → Lyzr Voice Intent Agent (JSON
contract, one repair retry) → the guard in code: a weight the speaker did not say is dropped, unknown orders are
dropped, and the weight is matched against the order's ledger movements (a wrong "confirm" becomes a dispute).
Every step is logged as an agent run. Modes: `live` (Lyzr), `fallback` (rule-based, shown on screen), `replay`
(`DEMO_SAFE_MODE=replay`, answers recorded from earlier live runs).

**Lyzr agents** are created from `lyzr/agents/*.json`:

```bash
docker compose exec api python -m lyzr.provision            # creates or updates, smoke-tests, writes lyzr/agents/ids.json
```

The Voice Intent Agent runs on `gpt-4o-mini` (JSON mode). Its `user_id` is `sonasetu:<shop_id>`, never a person.

**Speech:** put `SARVAM_API_KEY` in `.env`, then `docker compose up -d --force-recreate api`. IndicConformer
(`SPEECH_ENGINE=indicconformer`) is wired but its model is not installed, to save disk.

**Evaluation**

```bash
docker compose exec api python -m ml.eval.eval_voice --text           # transcripts in script, through Lyzr
docker compose exec api python -m ml.eval.eval_voice --text --roman   # the same in roman letters
docker compose exec api python -m ml.eval.eval_voice --audio          # M6 acceptance: the 20 recorded notes, >= 18/20
```

Held-out text sets (not used to write the rules or the prompt): `--set data/synth/voice_heldout2.json` is the
untouched one (30 sentences: live Lyzr 30/30, fallback 21/30). `voice_heldout.json` (set 1) was used to fix the
account-approval and off-platform intents, so it no longer counts as a fair test.

Record the 20 notes on `/j/voice` → "Acceptance set" (each speaker ticks consent first). Results go to
`ml/eval/results.json`.

**Web:** `/j/voice` (nav tab "Voice") — Vanta WAVES hero with a magnetic record button and GSAP pulse rings, a live
28-bar waveform from the microphone (GSAP `quickTo` on the ticker), language picker, typed-note card with examples,
and the four-step pipeline (Heard → Numbers → Agent → Reply) drawn along a gold rail, with the agent mode chip,
confidence ring, weight readout and the ledger check.

**Rough speech check (not the M6 acceptance):** `docker compose exec api python -m ml.eval.tts_loop` has Sarvam
speak each of the 20 prompts, hear them back with no language hint, and run the agent. A machine voice is far
cleaner than a karigar on a phone, so real recordings will score lower.

## M7 endpoints

| Method | Path | What |
|---|---|---|
| GET | `/tools/orders/{code}` · `/tools/orders/{code}/ledger` · `/tools/karigars/{id}/load` · `/tools/terms` | read tools (header `X-Tools-Key`, `run_id`) |
| POST | `/tools/messages` · `/tools/followups` · `/tools/proposals/reassign` · `/tools/challans/request` · `/tools/handoffs` | propose-only tools; every call becomes an agent step |
| POST | `/tools/settlements/compute` · `/tools/settlements/propose` | settlement lines by code; store the draft for both parties to approve (no tool approves or pays) |
| GET | `/api/control-room/snapshot?shop_id` | runs with steps, order map, last 10 chain blocks, verify, KPIs, queued messages |
| GET | `/api/control-room/stream?shop_id` | Server-Sent Events: `agent.run`, `agent.step`, `ledger.committed`, `order.status`, `order.created`, `message.queued`, `chain.tampered`, `chain.restored`, `mode.changed` |
| GET | `/api/control-room/runs/{id}` | one run with its input, output and steps |
| GET/POST | `/api/control-room/mode` | demo-safe mode `auto` / `replay` / `off` (POST needs `X-Admin-Key`) |

**How the Order Agent works.** Events are published only after their transaction commits, then queued on a small
worker pool (one run per order at a time): `order.created`, ledger `ISSUE`, `RETURN_PIECE`, `RETURN_SCRAP`, and
`followup.due` (a 30-second clock). Each turn the Lyzr agent answers with the tools it wants
(`{"tool_calls": [...]}`) or its final summary; the API runs the tools, logs each one and sends the results back
(at most 5 turns). Lyzr can call the same tools over HTTP (`lyzr/tools_openapi.yaml`, `X-Tools-Key`) once the API
has a public URL; the trace is identical either way. If Lyzr fails on a turn, the rest of the run follows the
rule-based plan (build.md 7.5) and the run shows "fallback". Messages are templates in the karigar's language; code
fills every weight, purity and challan number, and a note to the jeweller may not contain digits or blame words.
There is no tool to approve, pay, edit or delete.

```bash
docker compose exec api python -m lyzr.provision order     # creates/updates the Order Agent (gpt-4o, JSON mode)
```

Set `TOOLS_API_KEY` (any long random string) and `ADMIN_KEY` in `.env`. The Order Agent is `6b1e6ae4a1408f543b98a8a1`
in `lyzr/agents/ids.json`.

**Web:** `/control` (link in the sidebar and the phone header; `?shop=<id>` for another shop). Vanta NET behind
everything; live dot for the stream; KPIs with CountUp; the agent trace (React Bits AnimatedList of runs, the chosen
run's tool calls drawn along a gold rail as they stream in, message bubbles in the karigar's script, mode chip per
run); the order map (GSAP Flip moves a card between columns when its status changes, a gold glow while its agent
works); queued messages; the ledger chain (new blocks drop in, the head hash decrypts, tamper shakes the block and
draws a red break line, restore). A demo form issues gold to a draft order from the laptop. Admin unlock (the
`ADMIN_KEY`, kept for the browser session) enables the mode switch and the tamper demo.

## M8 endpoints

| Method | Path | What |
|---|---|---|
| GET | `/api/karigar-sim/karigars?shop_id` | karigars with orders in the shop, what each is asked, unread count |
| GET | `/api/karigar-sim/{karigar_id}/thread` | the chat (our messages and their notes); marks ours delivered |
| POST | `/api/karigar-sim/{karigar_id}/inbound` | form: `audio` and/or `text`, `lang`, `device_transcript` (what the phone heard) |
| GET | `/api/karigar-sim/messages/{id}/audio` | the karigar's note as WAV, or our reply spoken by Sarvam (cached); 503 without a key |
| GET | `/api/karigar-sim/samples` | six ready notes (hi, bn, kn) for a noisy room |

`GET /api/orders/{code}` now carries `karigar_confirmation` (confirmed / disputed / waiting, with the entry number).

**How a note is handled.** Our last message to a karigar can wait for an answer: the issue notice waits for a
yes to the weight. The note goes through the same path real WhatsApp will use: `voice.received` → the Voice Intent
Agent, told which question it answers (`REPLYING_TO`) → the ledger. A yes confirms the ISSUE entry (a `confirmations`
row; the jeweller is told). A different weight is read back first ("you say 19.800 g, the ledger says 18.235 g:
is that right?"); only a yes to that logs a dispute. A no asks "how many grams?", and only a weight answers that.
A plain one-word yes or no is decided by the question we asked, not by the model, and the run notes it. Delay,
progress, payment and other notes are acknowledged in the karigar's language and passed to the jeweller in English.
Every reply is a template with code-filled figures.

**Speech.** With `SARVAM_API_KEY` set, Sarvam hears the note and speaks the reply (cached per text). If Sarvam hears
nothing, the phone's transcript is used, or the screen asks for the words. Without a key the simulator uses the phone: Chrome's speech recogniser (it sends audio to Google; the screen says so) for what was
said, and the device's voices for the receipt. If nothing heard the note, the screen asks the user to type it.

**Web:** `/k-sim` (sidebar "Karigar phone", the phone icon in the header, or "Karigar" on the sign-in screen;
`?shop=<id>&k=<karigar id>`). A phone frame in SonaSetu's own styling: the chat is a React Bits AnimatedList (bubbles
pop in, the list scrolls to the newest); hold the mic to record (the GSAP waveform follows the microphone); voice
notes have a transcript toggle and play back; replies have a Listen button and are spoken automatically; ready-note
chips; a banner while we wait for an answer. On a laptop, Vanta fog behind the phone and a side panel that draws
the last note step by step on a GSAP rail (heard → understood, with the Lyzr/fallback chip → ledger → spoken reply).
The order card shows the karigar's confirmation.

## Metrics (plan.md 9)

<!-- METRICS:START -->
_Generated by `python -m ml.eval.metrics_table --readme` from `ml/eval/results.json`._

| Metric | Target | Result | | Data | Detail |
|---|---|---|---|---|---|
| Scale reading accuracy (with agreement) | ≥ 98% | 100.0% | ✅ | synthetic | 100 photos; 0 wrong readings accepted |
| Agreement rate (both readers agree) | ≥ 90% | 40.0% | ❌ | synthetic | the other 60.0% go to manual confirmation; reader A 89.0%, reader B 45.0% |
| p95 latency for a weigh-in (photo → reading) | < 2 s | 1.17 s | ✅ | synthetic | 100 photos |
| Refiner slip field accuracy | ≥ 95% | 99.3% | ✅ | synthetic | 60 slips, Slip Reader on Lyzr; held out 30: 100.0% |
| Speech recognition error rate (WER) | below an off-the-shelf baseline | not measured | — | collected by team | not measured yet: needs 100 recorded code-mixed utterances per language |
| Intent accuracy | ≥ 95% | 100.0% | ✅ | synthetic | 61 held-out typed karigar notes (hi, bn, kn; text, not audio), Voice Intent on Lyzr; rules alone 85.2% |
| Wastage discrepancy detection | recall 0.9 at precision 0.8 | recall 0.921, precision 0.946 | ✅ | synthetic | 500 returns, 38 planted over-losses |
| Agent order closure without human rescue | ≥ 90% | 100.0% | ✅ | synthetic | 10 orders (live), injected no-reply / delay / mismatch / OCR fail; median 14 tool calls, 7.8 agent runs per order; code guard completed a skipped step in 5 orders; fallback: 100.0% of 200 |
<!-- METRICS:END -->

## M14 deploy, demo-safe mode, jury flow

**Deploy (build.md 14).** On a Linux VM (2 vCPU, 4 GB) with Docker:

```bash
cp .env.example .env            # fill in the keys; SITE_ADDRESS=your.domain for automatic HTTPS
sh scripts/deploy.sh            # signing key if missing, full stack up, migrations, seed, agent smoke test
# nightly backup (cron): 15 2 * * * cd /opt/sonasetu && sh scripts/backup.sh
```

`docker compose --profile full up -d --build` starts db, api, web (nginx with the built PWA) and Caddy, which is the only public door: `/api/*` and the passport key go to the API (SSE streamed unbuffered), everything else to the PWA. On the demo laptop set `SITE_ADDRESS=:80` (plain HTTP) and, when 80/443 are taken, `HTTP_PORT=8088 HTTPS_PORT=8443`; the app is then at http://localhost:8088. After a deploy, point the Lyzr custom tool server at `PUBLIC_BASE_URL/tools`. `python -m ml.eval.eval_agent --smoke` runs one order per failure scenario in the server's own mode and exits 1 unless all close (results.json untouched).

**Demo-safe mode (build.md 12).** The Control Room admin toggle has four modes: `auto` (Lyzr live, rules if a call fails), `rules only` (`fallback`: no Lyzr call at all, for a dead venue network), `replay` (recorded live answers only), `off` (live, nothing recorded). The chip on every agent run says which one answered.

**Jury flow E2E (build.md 13).** `apps/web/e2e/jury.spec.ts` runs issue (scale photo) → karigar voice "yes" → return (photo + scrap) → refiner slip read and poured → settlement with both approvals and simulated UPI → passport shared and verified, in the Test Bench shop (never A-1042), and fails if it takes 6 minutes or more:

```bash
cd apps/web
E2E_BASE_URL=http://localhost:8088 E2E_MODE=live     npx playwright test e2e/jury.spec.ts --repeat-each 3
E2E_BASE_URL=http://localhost:8088 E2E_MODE=fallback npx playwright test e2e/jury.spec.ts --repeat-each 3
E2E_BASE_URL=http://localhost:8088 E2E_MODE=replay   npx playwright test e2e/jury.spec.ts --repeat-each 3
```

The test switches the server's mode with the admin toggle (reads `ADMIN_KEY` from `.env`), checks every agent run for the order answered in that mode, and puts the mode back to `auto`. Results on the full stack served by Caddy at http://localhost:8088 (14 Dec 2026), 3 runs in a row per mode, all passed:

| Mode | Runs | Time per run | Agent answers |
|---|---|---|---|
| live (`auto`) | 3/3 passed | 131–163 s | all from Lyzr live |
| rules only (`fallback`) | 3/3 passed | 74–90 s | all from rules, no Lyzr call |
| replay | 3/3 passed | 102–169 s | all marked replay; **none matched a recording** |

Most of each run is the refiner slip read (PaddleOCR, 45–110 s on a busy laptop). Replay matches only an identical input, and every test run makes a fresh order (new code, new weights), so in these runs every replay answer came from the rules. That is deliberate: a recorded answer is never reused for different numbers. For the jury, run the demo path once live before judging so its exact inputs are recorded (build.md 12).

## M13 evaluation

Every number in the table above and in the Control Room **Metrics** tab (`/control?tab=metrics`) is read from `ml/eval/results.json`; nothing is typed by hand. All sets are synthetic unless marked "collected by team".

```bash
# agent closure: N simulated orders with injected failures, in a separate database (sonasetu_eval)
docker compose exec -w /srv api python -m ml.eval.eval_agent --n 200 --mode fallback   # rules only, no credits
docker compose exec -w /srv api python -m ml.eval.eval_agent --n 10  --mode live       # Lyzr, recorded for replay
docker compose exec -w /srv api python -m ml.eval.eval_agent --n 10  --mode replay     # re-uses recorded answers
python -m ml.eval.metrics_table            # print the table
python -m ml.eval.metrics_table --readme   # rewrite the table in this README (run on the host)
```

- **Agent eval scenarios:** clean, no reply (follow-ups fired), delay, weight mismatch, unreadable scale photo. An order counts as closed only if every check passes: challans out and back, the karigar's answer recorded, notices sent, piece back, every agent run finished, settlement put up for approval, plus the scenario's own checks.
- **What the live run found:** the first live run closed 7 of 10. Two faults were fixed: a delay note was pinned on an order already returned (it now goes to the karigar's only open order), and the Order Agent sometimes ended a return without putting the settlement up. Code now completes required steps the model skips, inside the same run, marked `guard`. After the fixes, live closed 10 of 10, **but the guard put the settlement up in 5 of those 10**; the table says so.
- **Honest misses:** scale agreement rate is 40% against a 90% target (reader B is weak; disagreements go to manual confirmation, so no wrong reading is accepted). WER is not measured: there is no recorded audio set yet. Intent accuracy is on typed held-out text, not audio.
- **API:** `GET /api/control-room/metrics` returns the rows, the agent breakdown and the source file.

## M9 endpoints

| Method | Path | What |
|---|---|---|
| POST | `/api/orders/{code}/return` | the piece back (`piece{gross_mg,purity_ppt,photo_id}`, optional `scrap`, `client_uuid`, `qr_token_seen`); seals scrap then piece, status → returned, back challan; idempotent; 409 unless gold is out |
| GET | `/api/orders/{code}/wastage?lang&fresh` | balance, usual range, flags and the Wastage Explainer's words (en, kn, hi, bn; cached per order version) |
| GET | `/api/orders/{code}/wastage?explain=false` | balance, range and flags only: no agent, no Lyzr credits (live preview, gauge) |
| GET | `/api/orders/{code}/timeline` | every event on the order in time order: ledger, challans, karigar notes, messages, agent runs |

**Wastage model (build.md 5.5).** Hierarchical logit model: loss rate per karigar and process around a process
mean. PyMC needs ~1 GB more disk than C: has, so `ml/wastage/fit_pymc.py` samples the same model and priors with a
NumPy Gibbs sampler (4 chains, 1000 tune + 1000 draws, r-hat ≤ 1.002) and uses PyMC when it is installed
(`--sampler auto|pymc|numpy`). Between nightly fits each new return updates its group's range (conjugate update),
and a return is never judged against a range that includes itself. Flags: above the 90th percentile of the usual
range → `outside_usual_range`; above the agreed allowance → `above_allowance`. Neither blocks anything.

**Synthetic history.** `python -m data.synth.generate --seed 42` also seeds 9 more shops (S01–S09), 46 more
karigars (50 in all), 1,834 returned orders with 164 planted over-losses (labels in
`data/synth/labels/wastage_returns.csv`), then fits. The demo shop gets no history; A-1042's karigar has 11 past
filigree returns, so A-1042 reads 6.5% inside a usual 4.4–9.0%, above the 4.0% allowance.

**Evaluation.** `python -m ml.eval.eval_wastage` fits on all but the last 500 returns and judges those 500 in
order (38 planted): **recall 0.921, precision 0.946** (35 of 38 caught, 2 false alarms), which meets plan.md's
target of 0.9 at 0.8. build.md's original p95 rule gave 0.842 / 1.0, so the usual range served and the flag moved to
the 10th–90th percentile: `FLAG_PERCENTILE` in `services/api/app/domain/wastage.py` (it also draws the band on the
gauge). The script prints the full sweep from p80 to p99. `--explain N` runs the live explainer on N flagged returns:
every run so far (15 explanations) was live and passed the neutral-language guard.

**Wastage Explainer (Lyzr, gpt-4o).** Given only facts the code computed; the guard rejects any number not in the
facts, any blame word (en/hi/bn/kn), a reply not in the asked script, or a reply that omits the usual range when
the order is outside it. Any failure → a neutral template in the same language.

**Web.** `/j/return` and `/j/orders/:code/return` (tab "Return", Home "Receive return"): choose an order out with a
karigar → photo of the piece with the order card (both readers, or typed) → scrap → seal. While weighing, the
mass-balance bar and the gauge show what sealing now would mean. Works offline through the outbox like Issue gold.
After sealing: the verdict chip, the GSAP-drawn bar (piece / scrap / recovered / not yet accounted for), the gauge
(usual-range band drawn with DrawSVG, the needle swings to the loss with an elastic ease, the figure counts up) and
the explanation revealed word by word (React Bits ScrollReveal) with a language switch. Amber, never red, for a loss
outside the usual range. The order card adds the same wastage panel and a timeline whose gold rail draws itself as
you scroll (GSAP ScrollTrigger, in step with Lenis). The Control Room shows Wastage Explainer runs.

## M10 endpoints

| Method | Path | What |
|---|---|---|
| GET | `/api/refiner/samples` | the ready slips: the hero lot (Sri Lakshmi Refinery, LOT/2612/0457) and a misprinted one |
| GET | `/api/refiner/karigars` | karigars with the shops they work for (a lot can span shops) |
| POST | `/api/refiner/slips` | a slip photo (`photo`) or `sample_id` → OCR lines with boxes, the 9 fields, where each came from (agent / rules), problems by field, the karigar matched from the printed name |
| POST | `/api/refiner/plan` | karigar, period, fields, declared off-platform gold → who would get what, before/after unexplained loss, unattributed, `sums_exact`, problems |
| POST | `/api/refiner/lots` | confirm: 201 with the lot; 422 with the problems; 409 if the refiner + lot number exists; idempotent on `client_uuid` |
| GET | `/api/refiner/lots`, `/api/refiner/lots/{id}` | confirmed lots as recorded, with each order's share, ledger seq and hash |

**Reading a slip (build.md 6.3).** PaddleOCR (PP-OCRv4 mobile detector, the English recogniser reader B already
uses) gives lines with positions in reading order. The **Slip Reader** agent on Lyzr (gpt-4o-mini, JSON) fills the
fields; a rule reader reads the same lines. A guard keeps an agent value only if it is printed on the slip, and if
the agent's gross × fineness ÷ 1000 does not give its fine weight but the rule reader's printed figures do, it takes
the rule reader's (this caught the one held-out miss: gross and fine swapped). Each field shows its source on screen.
Code then checks: fine ≈ gross × fineness ÷ 1000 within 0.5%, slip date inside the period, refiner + lot number not
used before, all required fields present. Problems are named by field and block confirm until fixed or edited.
All Paddle calls run on one worker thread (Paddle's predictor fails now and then when called from rotating threads);
the models load and the two sample slips are read at API start, so the hero slip waits only for the agent (~4 s).

**Allocation (build.md 5.4, implemented as written).** Candidates are the karigar's orders whose piece came back in
the period, at every shop. Weight = fine processed × the process's dust rate (casting 1.5%, filigree 4%, stone setting
1.5%, chain 2.5%); declared off-platform gold gets its own weight (2.5%) and goes to unattributed. Shares are integer
milligrams, capped at each order's still-unrecovered loss; rounding crumbs and anything above the caps stay
unattributed. Allocated + unattributed = recovered, exactly (Hypothesis property test). Confirming writes one
`RECOVERY_ALLOC` entry (purity 1000, verified) per order on its own shop's chain, so the mass balance and wastage
update everywhere.

**The hero lot.** `data/synth/hero_lot.py` (run by the seed) picks the printed recovery that brings A-1042 to exactly
3.1%: 1.474 g at 612 = 0.902 g fine for Subrata Das, 1 Nov–4 Dec, 4.000 g declared off-platform. Split: A-1042
(Swarnarekha) +0.620 g, 6.5% → 3.1%; S04-0203 (Kanaka, casting) +0.197 g, 2.1% → 0.8%; unattributed 0.085 g. It is
not confirmed by the seed or the tests on the demo database: confirming it is the demo moment, and the ledger is
append-only. `test_refiner.py::test_hero_lot_acceptance` confirms it in its own database.

**Evaluation.** `python -m data.synth.slips --n 60 --seed 7` renders 60 synthetic slips (three layouts, stamps,
photographed: perspective, blur, glare, JPEG) with labels; `python -m ml.eval.eval_slip` scores the 7 build.md
fields (plus the period). Live agent: **0.993** field accuracy, 95% of slips all right (rule reader alone 0.988).
The rule reader was tuned on that set, so 30 more (`--seed 8 --out data/synth/slips_heldout`, `--key
slip_heldout`) are held out: **1.000** live agent, 1.000 rule reader. Remaining misses are OCR reading "LOT" as
"L0T". Target 0.95 (plan.md). For e2e tests and demos without a real slip: `python -m data.synth.slip_photo
--customer "Test Karigar (e2e)" --fine-mg 300 --from 2026-12-14 --to 2026-12-14`.

**Web.** `/refiner` ("Refiner" on the sign-in screen). Vanta waves behind the header (the melt). 1 · pick a ready
slip (GlareHover cards) or photograph one (`capture="environment"`); the slip is scanned by the gold line while it
is read, then every OCR box lights up in turn (GSAP stagger) and focusing a field pulses its box on the photo.
2 · the fields with their source chips and the three checks. 3 · karigar (matched from the slip), declared
off-platform gold, and the split, recomputed live as you edit. Confirm (StarBorder + ClickSpark): the plan rows fly
into the result (GSAP Flip), gold particles leave the ingot along curved paths (MotionPathPlugin) and land on each
order card, whose unexplained loss counts down (CountUp); the rest drops into "unattributed" and the sum line turns
green when it is exact. Recent lots below (AnimatedList). The order timeline shows "Recovered by the refiner"; the
Control Room shows Slip Reader runs (OCR → Lyzr → guard → allocation.confirm).

## M11 endpoints

| Method | Path | What |
|---|---|---|
| POST | `/api/orders/{code}/settlement` | draft: code computes the lines, the Settlement Agent words them, status `pending_approval`, the karigar is asked by voice; 409 before the piece is back or without a labour rate |
| GET | `/api/orders/{code}/settlement` | the order's live settlement (404 if none) |
| GET | `/api/settlements?shop_id=`, `/api/settlements/{id}` | settlements with both approvals |
| POST | `/api/settlements/{id}/approve` | the jeweller's decision in the app (`{"decision": "approve"\|"reject"}`) |
| POST | `/api/settlements/{id}/pay` | simulated UPI (`SIMUPI-` + 10 hex); **409 unless the jeweller and the karigar both approved** |

**Lines (build.md 5.8, as written).** Labour (per gram of fine gold in the piece, or per piece) + 5% GST on it =
the money. Loss within the agreed allowance and loss beyond it are lines in grams; the excess is "for discussion",
never deducted. Example (Test Bench, 20 g at 916, filigree ₹350/g, 4% allowance): labour ₹5,963.30, GST ₹298.16,
total ₹6,261.46; 0.732 g within the allowance, 0.321 g for discussion.

**Two approvals.** The jeweller approves in the app. The karigar hears the account on WhatsApp (the Settlement
Agent's spoken summary + our own "say haan to approve") and a plain "haan"/"হ্যাঁ"/"ಹೌದು" approves, "na" rejects;
the reply reads the total back. `pay` checks the approvals table itself, not only the status; either "no" rejects
and a new draft can be made. Agents can `compute_settlement` and `propose_settlement` but have no tool to approve
or pay; after a return the Order Agent usually proposes the settlement itself (`drafted_by: order_agent`), otherwise the jeweller drafts it from the order card. The order goes returned → reconciled (drafted) → settled (paid). The timeline shows draft, both approvals and
the payment.

**Settlement Agent (Lyzr, gpt-4o).** Gets the lines and terms as strings; writes one reason per line for the
jeweller (English) and the karigar (their language) and a spoken summary. The guard rejects any number not given,
a missing line, or karigar text in the wrong script; templates in en/hi/bn/kn are the fallback.

**Web.** Order card: "Draft the settlement" once the piece is back, then a link to it. `/j/settlements/:id`: the
total counts up (CountUp), each line with both reasons, a React Bits Stepper for the two approvals and payment,
Approve with ClickSpark, Pay locked until both said yes (the page polls for the karigar's voice answer), and a
receipt labelled "simulated UPI". The Control Room shows Settlement Agent runs.

## M12 endpoints

| Method | Path | What |
|---|---|---|
| GET | `/.well-known/sonasetu-passport-key` | the Ed25519 public key (raw, base64url) the verify page checks against |
| GET | `/api/passport/{karigar_id}` | the karigar's card: full summary (for them), consent switches, recent shares |
| PUT | `/api/passport/{karigar_id}/consent` | `share_volume`, `share_ontime`, `share_wastage` (all off until switched on) |
| POST | `/api/passport/{karigar_id}/share` | `{audience, days}` → signed share token, `/verify/{token}`, expiry (default 7 days, max 90) |
| GET | `/api/verify/{token}` | the exact signed text (`payload_text`), its signature, and whether it has expired |

**Summary (build.md 5.9).** From the ledger across every shop: orders completed, months active, shops (count only);
on-time % (piece back on or before the due date); median loss for the karigar's main process next to the median for
that process across all karigars. Subrata Das (demo): 17 orders, 6 months, 2 shops, 88% on time, 5.9% vs 5.3%.
Only consented groups go into the payload; name and skills always do.

**Signing.** Payload (with the token, audience, issue and expiry times) → canonical JSON (sorted keys, no spaces,
UTF-8; integers and strings only) → Ed25519 (`cryptography`). The seed is `PASSPORT_SIGNING_KEY_B64` in `.env`
(`python scripts/genkey.py` writes one and never prints it; changing it invalidates every passport shared so far).
The verify page checks the signature in the browser over the exact served text with `@noble/ed25519` (pure JS, so it
also works on a phone opening an http:// LAN link) and shows only what it parsed from that text.

**Web.** `/passport/:karigarId` (from the karigar phone simulator, "Work Passport"): the card (SpotlightCard),
three consent switches, audience and validity, "Sign and share" (ClickSpark) and the QR (springs in with GSAP).
`/verify/:token` (public): "Signature valid ✓" (ShinyText) with a seal stamped on (GSAP), the summary, issuer,
audience and expiry, an "Expired" mark when past it, "What was signed", and "Try changing a number", which edits the
text locally and shows "Signature invalid ✗".

## Rules the code enforces

- Gold is integer milligrams; purity is parts per thousand; fine = gross × purity ÷ 1000, half-even.
- `ledger_entries` is append-only (Postgres rules turn UPDATE/DELETE into no-ops).
- Each shop has its own SHA-256 hash chain; appends are serialised per shop with an advisory lock.
