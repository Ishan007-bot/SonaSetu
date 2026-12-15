// M11 acceptance (build.md section 15): "Settlement + approvals + simulated UPI: cannot pay without both approvals".
// A Test Bench order is issued and returned by API; the jeweller drafts the settlement from the order card (code
// computes the lines, the Settlement Agent words them), approves in the app, and still cannot pay; the karigar
// answers the spoken summary with a plain "হ্যাঁ" on the simulator; only then does Pay unlock and give a SIMUPI reference.
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const API = "http://localhost:8000";

test("cannot pay without both approvals; both yes -> simulated UPI", async ({ page, request }) => {
  const shops = await (await request.get(`${API}/api/shops`)).json();
  const shop = shops.find((s: { name: string }) => s.name.startsWith("Test Bench"));
  const karigar = (await (await request.get(`${API}/api/shops/${shop.id}/karigars`)).json())[0];
  const order = await (await request.post(`${API}/api/orders`, {
    data: { shop_id: shop.id, karigar_id: karigar.id, process: "filigree", design: "E2E settle kada", pieces: 1 } })).json();
  const now = () => new Date().toISOString();
  expect((await request.post(`${API}/api/orders/${order.code}/issue`, { data: {
    client_uuid: crypto.randomUUID(), client_created_at: now(), gross_mg: 20000, purity_ppt: 916, qr_token_seen: order.qr_token } })).status()).toBeLessThan(300);
  expect((await request.post(`${API}/api/orders/${order.code}/return`, { data: {
    client_uuid: crypto.randomUUID(), client_created_at: now(),
    piece: { gross_mg: 18600, purity_ppt: 916 }, scrap: { gross_mg: 250, purity_ppt: 916 } } })).status()).toBeLessThan(300);

  await page.goto("/login");
  await page.getByTestId("role-jeweller").click();
  await page.getByRole("button", { name: "Send code" }).click();
  await page.getByTestId("otp-continue").click();
  await page.getByTestId("shop-option").filter({ hasText: "Test Bench" }).click();
  await expect(page.getByTestId("gold-out")).toBeVisible();

  await page.goto(`/j/orders/${order.code}`);
  // the jeweller drafts it, unless the Order Agent already proposed it after the return (build.md 7.4)
  const cta = page.getByTestId("settle-cta").or(page.getByTestId("open-settlement"));
  await cta.first().click({ timeout: 30_000 });
  const s = page.getByTestId("settlement");
  await expect(s).toBeVisible({ timeout: 60_000 });
  await expect(s).toHaveAttribute("data-status", "pending_approval");
  await expect(page.getByTestId("settlement-total")).toHaveAttribute("data-paise", "626146");
  await expect(page.getByTestId("settlement-lines").locator("li")).toHaveCount(4);      // excess loss: a line, not a deduction
  await expect(page.getByTestId("settlement-lines")).toContainText("not deducted");
  await expect(page.getByTestId("pay")).toBeDisabled();
  const id = page.url().split("/").pop()!;

  await page.getByTestId("approve").click();
  await expect(page.getByTestId("party-you (jeweller)")).toHaveAttribute("data-decision", "approve");
  await expect(page.getByTestId("pay")).toBeDisabled();                                  // the karigar has not said yes
  expect((await request.post(`${API}/api/settlements/${id}/pay`)).status()).toBe(409);

  const said = await (await request.post(`${API}/api/karigar-sim/${karigar.id}/inbound`, { multipart: { text: "হ্যাঁ", lang: "bn" } })).json();
  expect(said.intent.intent).toBe("approve_settlement");
  await expect(page.getByTestId("pay")).toBeEnabled({ timeout: 15_000 });                 // the page polls
  await page.getByTestId("pay").click();
  await expect(s).toHaveAttribute("data-status", "paid");
  await expect(page.getByTestId("upi-ref")).toHaveText(/^SIMUPI-[0-9A-F]{10}$/);
  await expect(page.getByTestId("paid-receipt")).toContainText("simulated");
  await page.screenshot({ path: path.join(ROOT, "apps/web/e2e/screens/settlement-paid.png"), fullPage: true });

  await page.goto(`/j/orders/${order.code}`);
  await expect(page.getByTestId("open-settlement")).toContainText("SIMUPI-");
});


test("real UPI: QR and link for the karigar's UPI id, paid with the bank's UTR", async ({ page, request }) => {
  const shops = await (await request.get(`${API}/api/shops`)).json();
  const shop = shops.find((s: { name: string }) => s.name.startsWith("Test Bench"));
  const karigar = (await (await request.get(`${API}/api/shops/${shop.id}/karigars`)).json())[0];
  const order = await (await request.post(`${API}/api/orders`, {
    data: { shop_id: shop.id, karigar_id: karigar.id, process: "filigree", design: "E2E real upi", pieces: 1 } })).json();
  const now = () => new Date().toISOString();
  await request.post(`${API}/api/orders/${order.code}/issue`, { data: {
    client_uuid: crypto.randomUUID(), client_created_at: now(), gross_mg: 20000, purity_ppt: 916, qr_token_seen: order.qr_token } });
  await request.post(`${API}/api/orders/${order.code}/return`, { data: {
    client_uuid: crypto.randomUUID(), client_created_at: now(),
    piece: { gross_mg: 18600, purity_ppt: 916 }, scrap: { gross_mg: 250, purity_ppt: 916 } } });
  await request.put(`${API}/api/karigars/${karigar.id}/upi`, { data: { upi_id: "e2e.karigar@okbank" } });
  const draft = await request.post(`${API}/api/orders/${order.code}/settlement`);
  const sid = (await (draft.ok() ? draft : await request.get(`${API}/api/orders/${order.code}/settlement`)).json()).id;

  await page.goto("/login");
  await page.getByTestId("role-jeweller").click();
  await page.getByRole("button", { name: "Send code" }).click();
  await page.getByTestId("otp-continue").click();
  await page.getByTestId("shop-option").filter({ hasText: "Test Bench" }).click();
  await expect(page.getByTestId("gold-out")).toBeVisible();
  await page.goto(`/j/settlements/${sid}`);
  await expect(page.getByTestId("real-upi")).toHaveCount(0);                              // not before both approve
  await page.getByTestId("approve").click();
  await request.post(`${API}/api/karigar-sim/${karigar.id}/inbound`, { multipart: { text: "হ্যাঁ", lang: "bn" } });
  const qr = page.getByTestId("upi-qr");
  await expect(qr).toBeVisible({ timeout: 20_000 });
  expect(await qr.getAttribute("data-link")).toMatch(/^upi:\/\/pay\?pa=e2e\.karigar%40okbank&pn=.*&am=6261\.46&cu=INR/);
  await expect(page.getByTestId("pay-utr")).toBeDisabled();
  await page.getByTestId("utr-input").fill("412345678901");
  await page.getByTestId("pay-utr").click();
  await expect(page.getByTestId("upi-ref")).toHaveText("412345678901");
  await expect(page.getByTestId("paid-note")).toContainText("cannot see the bank");
  await page.screenshot({ path: path.join(ROOT, "apps/web/e2e/screens/settlement-real-upi.png"), fullPage: true });
});
