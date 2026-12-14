// M14 acceptance (build.md 13 and 15): the jury flow end to end on the deployed URL, in under 6 minutes:
// issue (scale photo) -> karigar confirms by voice -> return (photo + scrap) -> refiner slip read and poured ->
// settlement with both approvals and simulated UPI -> passport shared and verified on the phone.
// Run in each demo-safe mode (E2E_MODE = live | fallback | replay); the test switches the server's mode through the
// admin toggle and puts it back to auto afterwards. Against the deployed stack:
//   E2E_BASE_URL=http://localhost:8088 E2E_MODE=replay npx playwright test e2e/jury.spec.ts --repeat-each 3
// Everything happens in the Test Bench shop; the hero order A-1042 and its refiner lot are never touched.
import { execSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const API = process.env.E2E_BASE_URL ?? "http://localhost:8000";     // the deployed stack serves /api on the same origin
const MODE = (process.env.E2E_MODE ?? "live") as "live" | "fallback" | "replay";
const SERVER_MODE = { live: "auto", fallback: "fallback", replay: "replay" }[MODE];
const ADMIN = /^ADMIN_KEY=(.*)$/m.exec(readFileSync(path.join(ROOT, ".env"), "utf-8"))?.[1]?.trim() ?? "";
const istToday = () => new Date(Date.now() + 5.5 * 3600e3).toISOString().slice(0, 10);
const sh = (cmd: string) => execSync(cmd, { cwd: ROOT, env: { ...process.env, MSYS_NO_PATHCONV: "1" } })
  .toString().trim().split("\n").pop()!;

test.use({ permissions: ["microphone"] });

async function setMode(request: APIRequestContext, mode: string) {
  const r = await request.post(`${API}/api/control-room/mode`, { data: { mode }, headers: { "x-admin-key": ADMIN } });
  expect(r.status(), "ADMIN_KEY in .env must match the server").toBe(200);
}

async function muteSpeech(page: Page) {
  // receipts are spoken; record instead of playing them in a headless browser
  await page.addInitScript(() => {
    if ("speechSynthesis" in window)
      window.speechSynthesis.speak = (u: SpeechSynthesisUtterance) => { setTimeout(() => u.onend?.(new Event("end") as SpeechSynthesisEvent), 200); };
    HTMLMediaElement.prototype.play = function (this: HTMLMediaElement) {
      setTimeout(() => this.onended?.(new Event("ended")), 200);
      return Promise.resolve();
    };
  });
}

async function scaleStep(page: Page, photo: string, grams: string) {
  await page.getByTestId("gallery-input").setInputFiles(path.join(ROOT, photo));
  const agreed = page.getByTestId("reading-agreed"), manual = page.getByTestId("reading-manual");
  await expect(agreed.or(manual)).toBeVisible({ timeout: 45_000 });
  if (await manual.isVisible()) await page.getByTestId("reading-input").fill(grams);    // readers disagreed: typed
  await page.getByTestId("reading-next").click();
}

test.beforeAll(async ({ request }) => { await setMode(request, SERVER_MODE); });
test.afterAll(async ({ request }) => { await setMode(request, "auto"); });

test(`jury flow, ${MODE} mode: issue -> confirm -> return -> refiner -> settle -> passport verify`, async ({ page, request }) => {
  test.setTimeout(6 * 60_000);                                                  // build.md 13: under 6 minutes
  const t0 = Date.now();
  await muteSpeech(page);
  const shops = await (await request.get(`${API}/api/shops`)).json();
  const shop = shops.find((s: { name: string }) => s.name.startsWith("Test Bench"));
  expect(shop, "run the demo seed: python -m data.synth.generate").toBeTruthy();
  const karigar = (await (await request.get(`${API}/api/shops/${shop.id}/karigars`)).json())[0];
  const order = await (await request.post(`${API}/api/orders`, { data: {
    shop_id: shop.id, karigar_id: karigar.id, process: "filigree", design: `Jury flow (${MODE})`, pieces: 1 } })).json();
  const code: string = order.code;
  const step = (name: string) => test.info().annotations.push({ type: name, description: `${Math.round((Date.now() - t0) / 1000)} s` });

  // 1. issue: the jeweller photographs the scale with the order card beside it
  const issuePhoto = sh(`docker compose exec -T api python -m data.synth.issue_photo --code ${code} --reading 19.907`);
  await page.goto("/login");
  await page.getByTestId("role-jeweller").click();
  await page.getByRole("button", { name: "Send code" }).click();
  await page.getByTestId("otp-continue").click();
  await page.getByTestId("shop-option").filter({ hasText: "Test Bench" }).click();
  await expect(page.getByTestId("gold-out")).toBeVisible();
  await page.goto(`/j/issue?order=${code}`);
  await page.getByTestId("order-next").click();
  await scaleStep(page, issuePhoto, "19.907");
  await page.getByTestId("seal").click();
  await expect(page.getByTestId("receipt")).toHaveAttribute("data-status", "synced", { timeout: 30_000 });
  step("issued");

  // 2. the karigar's phone gets the notice from the Order Agent and confirms with a Bengali "yes"
  await page.goto(`/k-sim?shop=${shop.id}&k=${karigar.id}`);
  await expect(page.getByTestId("bubble-out").filter({ hasText: code }).first()).toBeVisible({ timeout: 90_000 });
  await page.getByTestId("sample-bn-yes").click();
  await expect(page.locator('[data-testid="bubble-out"][data-template="confirm_receipt"]').filter({ hasText: code }))
    .toBeVisible({ timeout: 60_000 });
  expect((await (await request.get(`${API}/api/orders/${code}`)).json()).karigar_confirmation.status).toBe("confirmed");
  step("confirmed");

  // 3. the piece comes back: photo of the piece on the scale, scrap typed, sealed
  const returnPhoto = sh(`docker compose exec -T api python -m data.synth.issue_photo --code ${code} --reading 18.600`);
  await page.goto("/j/return");
  await page.getByTestId(`ret-${code}`).click();
  await page.getByTestId("ret-next").click();
  await scaleStep(page, returnPhoto, "18.600");
  await page.getByTestId("scrap-input").fill("0.250");
  await expect(page.getByTestId("return-preview").first().getByTestId("gauge")).toBeVisible();
  await page.getByTestId("seal").click();
  await expect(page.getByTestId("return-receipt")).toHaveAttribute("data-status", "synced", { timeout: 60_000 });
  step("returned");

  // 4. the refiner's slip for this karigar is read, checked, confirmed and poured onto the order
  const slip = sh(`docker compose exec -T api python -m data.synth.slip_photo --customer "${karigar.name}" --fine-mg 300 --from ${istToday()} --to ${istToday()}`);
  await page.goto("/refiner");
  await page.getByTestId("slip-input").setInputFiles(path.join(ROOT, slip));
  await expect(page.getByTestId("slip-fields")).toBeVisible({ timeout: 120_000 });
  await expect(page.getByTestId("karigar-select")).toHaveValue(karigar.id);
  await expect(page.getByTestId("plan")).toContainText(code, { timeout: 20_000 });
  await page.getByTestId("confirm-lot").click();
  await expect(page.getByTestId("pour")).toHaveAttribute("data-done", "true", { timeout: 30_000 });
  await expect(page.getByTestId(`lot-order-${code}`)).toBeVisible();
  await expect(page.getByTestId("sums")).toHaveAttribute("data-exact", "true");
  step("refined");

  // 5. settlement: drafted (by the Order Agent after the return, or by the jeweller), both say yes, then pay
  await page.goto(`/j/orders/${code}`);
  await page.getByTestId("settle-cta").or(page.getByTestId("open-settlement")).first().click({ timeout: 45_000 });
  const s = page.getByTestId("settlement");
  await expect(s).toHaveAttribute("data-status", "pending_approval", { timeout: 60_000 });
  await expect(page.getByTestId("pay")).toBeDisabled();
  await page.getByTestId("approve").click();
  await expect(page.getByTestId("pay")).toBeDisabled();                                 // the karigar has not said yes
  const said = await (await request.post(`${API}/api/karigar-sim/${karigar.id}/inbound`, { multipart: { text: "হ্যাঁ", lang: "bn" } })).json();
  expect(said.intent.intent).toBe("approve_settlement");
  await expect(page.getByTestId("pay")).toBeEnabled({ timeout: 20_000 });
  await page.getByTestId("pay").click();
  await expect(s).toHaveAttribute("data-status", "paid");
  await expect(page.getByTestId("upi-ref")).toHaveText(/^SIMUPI-[0-9A-F]{10}$/);
  step("settled");

  // 6. the karigar shares a passport; the lender's phone opens the QR link and checks the signature
  await page.goto(`/passport/${karigar.id}`);
  for (const k of ["share_volume", "share_ontime"]) {
    const sw = page.getByTestId(`consent-${k}`);
    if ((await sw.getAttribute("aria-checked")) !== "true") await sw.click();
  }
  await page.getByTestId("share").click();
  const url = (await page.getByTestId("share-qr").getAttribute("data-url"))!;
  await page.goto(url);
  await expect(page.getByTestId("verify-status")).toHaveAttribute("data-valid", "true");
  await page.getByTestId("tamper").click();
  await expect(page.getByTestId("verify-status")).toHaveAttribute("data-valid", "false");
  step("verified");

  // the agent runs for this order answered in the mode we asked for (live may fall back on a failed call: it is
  // shown on the run, and allowed)
  const snap = await (await request.get(`${API}/api/control-room/snapshot?shop_id=${shop.id}`)).json();
  const mine = (snap.runs as { order_code: string; mode: string }[]).filter((r) => r.order_code === code);
  const allowed = { live: ["live", "fallback"], fallback: ["fallback"], replay: ["replay"] }[MODE];
  for (const r of mine) expect(allowed).toContain(r.mode);
  test.info().annotations.push({ type: "agent modes", description: mine.map((r) => r.mode).join(", ") });
  expect(Date.now() - t0).toBeLessThan(6 * 60_000);
});
