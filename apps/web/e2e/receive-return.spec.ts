// M9 acceptance (build.md section 15): "Planted over-loss flagged with a neutral explanation".
// Gold is issued by API in the Test Bench shop; the piece comes back through the Receive return screen with
// far more loss than this karigar's usual range for filigree, so the gauge, the verdict and the Wastage
// Explainer's words must all show it, in neutral language. A second test returns offline and syncs later.
import { execSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");          // sonasetu/
const API = "http://localhost:8000";
const SHOTS = path.join(ROOT, "apps/web/e2e/screens");
const BLAME = /\b(theft|stole|steal|cheat|fraud|dishonest|suspicious|guilty)\b|चोरी|चोर|ধোঁকা|চুরি|ಕಳ್ಳ|ಕಳವು/i;

async function issuedOrder(request: APIRequestContext, grossMg: number) {
  const shops = await (await request.get(`${API}/api/shops`)).json();
  const shop = shops.find((s: { name: string }) => s.name.startsWith("Test Bench"));
  expect(shop, "run the demo seed: python -m data.synth.generate").toBeTruthy();
  const karigars = await (await request.get(`${API}/api/shops/${shop.id}/karigars`)).json();
  const res = await request.post(`${API}/api/orders`, {
    data: { shop_id: shop.id, karigar_id: karigars[0].id, process: "filigree", design: "E2E return jhumka", pieces: 1 },
  });
  expect(res.status()).toBe(201);
  const order = await res.json();
  const issue = await request.post(`${API}/api/orders/${order.code}/issue`, {
    data: { client_uuid: crypto.randomUUID(), client_created_at: new Date().toISOString(), gross_mg: grossMg,
            purity_ppt: 916, photo_id: null, qr_token_seen: order.qr_token },
  });
  expect(issue.status()).toBeLessThan(300);
  return { shop, order };
}

async function signIn(page: Page) {
  await page.goto("/login");
  await page.getByTestId("role-jeweller").click();
  await page.getByRole("button", { name: "Send code" }).click();
  await page.getByTestId("otp-continue").click();
  await page.getByTestId("shop-option").filter({ hasText: "Test Bench" }).click();
  await expect(page.getByTestId("gold-out")).toBeVisible();
}

test("a planted over-loss is flagged with a neutral explanation", async ({ page, request }) => {
  test.setTimeout(120_000);
  // 20.000 g issued at 916 = 18.320 g fine; back: piece 16.000 g + scrap 0.500 g -> 17.5% loss, far above filigree
  const { order } = await issuedOrder(request, 20000);
  const photo = execSync(`docker compose exec -T api python -m data.synth.issue_photo --code ${order.code} --reading 16.000`,
    { cwd: ROOT }).toString().trim();

  await signIn(page);
  await page.goto("/j/return");
  await page.getByTestId(`ret-${order.code}`).click();
  await page.getByTestId("ret-next").click();
  await page.getByTestId("gallery-input").setInputFiles(path.join(ROOT, photo));
  const agreed = page.getByTestId("reading-agreed"), manual = page.getByTestId("reading-manual");
  await expect(agreed.or(manual)).toBeVisible({ timeout: 30_000 });
  if (await manual.isVisible()) await page.getByTestId("reading-input").fill("16.000");
  await page.getByTestId("reading-next").click();

  // scrap, and the live preview: the bar and the gauge before anything is sealed
  await page.getByTestId("scrap-input").fill("0.500");
  const preview = page.getByTestId("return-preview").first();
  await expect(preview.getByTestId("gauge")).toHaveAttribute("data-ppt", "175");
  await expect(preview.getByTestId("verdict")).toContainText("Outside the usual range");
  await expect(page.getByText("seen in photo ✓")).toBeVisible();
  await page.waitForTimeout(1200);
  await page.screenshot({ path: `${SHOTS}/r1-preview.png`, fullPage: true });
  await page.getByTestId("seal").click();

  // sealed: verdict, balance, gauge and the explainer's words
  const receipt = page.getByTestId("return-receipt");
  await expect(receipt).toHaveAttribute("data-status", "synced", { timeout: 45_000 });
  await expect(receipt.getByTestId("verdict")).toContainText("Outside the usual range");
  await expect(receipt.getByTestId("verdict")).toHaveAttribute("data-flags", /outside_usual_range/);
  await expect(receipt.getByTestId("gauge")).toHaveAttribute("data-ppt", "175");
  const expl = receipt.getByTestId("explanation");
  await expect(expl).toHaveAttribute("data-mode", /live|fallback|replay/, { timeout: 60_000 });
  await expect(expl.getByTestId("next-step")).toBeVisible();
  const words = await expl.innerText();
  expect(words).not.toMatch(BLAME);
  test.info().annotations.push({ type: "explainer", description: (await expl.getAttribute("data-mode")) ?? "" });
  await page.waitForTimeout(2500);
  await page.screenshot({ path: `${SHOTS}/r2-verdict.png`, fullPage: true });

  // the server agrees, and the back challan exists
  const w = await (await request.get(`${API}/api/orders/${order.code}/wastage`)).json();
  expect(w.assessment.flags).toContain("outside_usual_range");
  expect(w.assessment.balance.wastage_ppt).toBe(175);
  const o = await (await request.get(`${API}/api/orders/${order.code}`)).json();
  expect(o.status).toBe("returned");
  const challans = await (await request.get(`${API}/api/challans?shop_id=${o.shop_id}&order_code=${order.code}`)).json();
  expect(challans.map((c: { direction: string }) => c.direction).sort()).toEqual(["back", "out"]);

  // the order card: wastage panel and timeline
  await page.goto(`/j/orders/${order.code}`);
  await expect(page.getByTestId("wastage-panel").getByTestId("verdict")).toContainText("Outside the usual range");
  const tl = page.getByTestId("order-timeline");
  await expect(tl.locator('[data-kind="return_piece"]')).toHaveCount(1);
  await expect(tl.locator('[data-kind="return_scrap"]')).toHaveCount(1);
  await expect(tl.locator('[data-kind="issue"]')).toHaveCount(1);
});

test("receive a return offline, then it seals when back online", async ({ page, context, request }) => {
  test.setTimeout(120_000);
  // 10.000 g issued = 9.160 g fine; back 9.700 g (8.885 fine) + 0.100 g scrap (0.092) -> 2.0% loss, a normal return
  const { order } = await issuedOrder(request, 10000);
  const photo = execSync(`docker compose exec -T api python -m data.synth.issue_photo --code ${order.code} --reading 9.700`,
    { cwd: ROOT }).toString().trim();
  await signIn(page);
  await page.evaluate(async () => { await navigator.serviceWorker.ready; });
  await page.goto("/j/return");
  await expect(page.getByTestId(`ret-${order.code}`)).toBeVisible();

  await context.setOffline(true);
  await page.getByTestId(`ret-${order.code}`).click();
  await page.getByTestId("ret-next").click();
  await page.getByTestId("gallery-input").setInputFiles(path.join(ROOT, photo));
  await expect(page.getByTestId("reading-manual")).toBeVisible();
  await page.getByTestId("reading-input").fill("9.700");
  await page.getByTestId("reading-next").click();
  await page.getByTestId("scrap-input").fill("0.100");
  await page.getByTestId("seal").click();
  await expect(page.getByTestId("return-receipt")).toHaveAttribute("data-status", "pending");
  let o = await (await request.get(`${API}/api/orders/${order.code}`)).json();
  expect(o.status).toBe("issued");                                  // nothing has reached the server

  await context.setOffline(false);
  const receipt = page.getByTestId("return-receipt");
  await expect(receipt).toHaveAttribute("data-status", "synced", { timeout: 45_000 });
  await expect(receipt.getByTestId("verdict")).not.toContainText("Outside the usual range");
  o = await (await request.get(`${API}/api/orders/${order.code}`)).json();
  expect(o.status).toBe("returned");
  expect(o.balance.piece).toBe(8885);
  expect(o.balance.scrap).toBe(92);
});
