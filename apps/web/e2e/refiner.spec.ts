// M10 acceptance (build.md section 15): "Refiner slip OCR + Slip Reader + allocation + animation".
// A Test Bench order is issued and returned by API today; a refiner slip for the Test Bench karigar is rendered on
// demand (data/synth/slip_photo.py), photographed in through the Refiner page, read (PaddleOCR + Slip Reader), checked,
// confirmed, and poured: the order's unexplained loss must fall, the unattributed rest must show, and the sums must be
// exact. The hero lot (A-1042, 6.5% -> 3.1%) is NOT confirmed here: it is the live demo moment and the ledger is
// append-only; the backend test test_refiner.py::test_hero_lot_acceptance proves it in its own database.
import { execSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test, type APIRequestContext } from "@playwright/test";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");          // sonasetu/
const API = "http://localhost:8000";
const SHOTS = path.join(ROOT, "apps/web/e2e/screens");
const istToday = () => new Date(Date.now() + 5.5 * 3600e3).toISOString().slice(0, 10);

async function returnedOrder(request: APIRequestContext) {
  const shops = await (await request.get(`${API}/api/shops`)).json();
  const shop = shops.find((s: { name: string }) => s.name.startsWith("Test Bench"));
  expect(shop, "run the demo seed: python -m data.synth.generate").toBeTruthy();
  const karigar = (await (await request.get(`${API}/api/shops/${shop.id}/karigars`)).json())[0];
  const res = await request.post(`${API}/api/orders`, {
    data: { shop_id: shop.id, karigar_id: karigar.id, process: "filigree", design: "E2E refiner bangle", pieces: 1 },
  });
  expect(res.status()).toBe(201);
  const order = await res.json();
  const now = () => new Date().toISOString();
  const issue = await request.post(`${API}/api/orders/${order.code}/issue`, {
    data: { client_uuid: crypto.randomUUID(), client_created_at: now(), gross_mg: 20000, purity_ppt: 916,
            photo_id: null, qr_token_seen: order.qr_token },
  });
  expect(issue.status()).toBeLessThan(300);
  const back = await request.post(`${API}/api/orders/${order.code}/return`, {
    data: { client_uuid: crypto.randomUUID(), client_created_at: now(),
            piece: { gross_mg: 18600, purity_ppt: 916 }, scrap: { gross_mg: 250, purity_ppt: 916 } },
  });
  expect(back.status()).toBeLessThan(300);
  return { order, karigar };
}

test("misprinted slip: the fine weight that does not add up is flagged on its field and blocks confirm", async ({ page }) => {
  await page.goto("/refiner");
  await page.getByTestId("sample-misprint").click();
  await expect(page.getByTestId("slip-fields")).toBeVisible({ timeout: 90_000 });
  const fine = page.getByTestId("field-fine_weight_g");
  await expect(fine).toHaveAttribute("data-bad", "true");
  await expect(fine).toContainText("0.5%");
  await expect(page.getByTestId("field-gross_weight_g")).toHaveAttribute("data-bad", "false");
  await expect(page.getByTestId("confirm-lot")).toBeDisabled();
  // correcting the printed figure by hand clears the problem (gross 1.474 g x 612 = 0.902 g)
  await fine.locator("input").fill("0.902");
  await expect(fine).toHaveAttribute("data-bad", "false", { timeout: 10_000 });
  await expect(fine).toContainText("edited");
  await expect(page.getByTestId("plan")).toBeVisible();
});

test("slip photo in, read, confirmed and poured: the order's unexplained loss falls and the sums are exact", async ({ page, request }) => {
  const { order, karigar } = await returnedOrder(request);
  const day = istToday();
  const slip = execSync(
    `docker compose exec -T api python -m data.synth.slip_photo --customer "${karigar.name}" --fine-mg 300 --from ${day} --to ${day}`,
    { cwd: ROOT, env: { ...process.env, MSYS_NO_PATHCONV: "1" } },
  ).toString().trim().split("\n").pop()!;

  await page.goto("/refiner");
  await page.getByTestId("slip-input").setInputFiles(path.join(ROOT, slip));
  await expect(page.getByTestId("slip-scan")).toBeVisible();
  await expect(page.getByTestId("slip-fields")).toBeVisible({ timeout: 90_000 });
  await expect(page.getByTestId("field-fine_weight_g").locator("input")).toHaveValue("0.3");
  await expect(page.getByTestId("field-customer_name").locator("input")).toHaveValue(/Test Karigar/i);
  await expect(page.getByTestId("karigar-select")).toHaveValue(karigar.id);      // matched from the printed name
  await expect(page.getByTestId("checks").locator('li[data-ok="false"]')).toHaveCount(0);
  const plan = page.getByTestId("plan");
  await expect(plan).toContainText(order.code, { timeout: 15_000 });
  await expect(plan).toContainText("✓");

  await page.getByTestId("confirm-lot").click();
  const pour = page.getByTestId("pour");
  await expect(pour).toBeVisible({ timeout: 20_000 });
  await expect(pour).toHaveAttribute("data-done", "true", { timeout: 20_000 });
  const card = page.getByTestId(`lot-order-${order.code}`);
  await expect(card).toBeVisible();
  const after = Number(await card.getByTestId("unexplained-after").getAttribute("data-ppt"));
  const before = Number(await card.getAttribute("data-before"));
  expect(after).toBeLessThanOrEqual(before);          // in tenths of a percent: a small share may not move it
  // exactly, in milligrams: the confirmed lot gave this order a share and its unexplained loss fell by it
  const lots = await (await request.get(`${API}/api/refiner/lots`)).json();
  const mine = lots[0].orders.find((o: { code: string }) => o.code === order.code);
  expect(mine.share_mg).toBeGreaterThan(0);
  expect(mine.unexplained_after_mg).toBe(mine.unexplained_before_mg - mine.share_mg);
  await expect(page.getByTestId("unattributed")).toBeVisible();
  await expect(page.getByTestId("sums")).toHaveAttribute("data-exact", "true");
  await page.screenshot({ path: path.join(SHOTS, "refiner-poured.png"), fullPage: true });

  // the share is on the order's own chain, as a verified RECOVERY_ALLOC, and on its timeline
  const timeline = await (await request.get(`${API}/api/orders/${order.code}/timeline`)).json();
  expect(timeline.items.some((i: { kind: string }) => i.kind === "recovery_alloc")).toBe(true);
  await expect(page.getByTestId("lot-row").first()).toBeVisible();
});
