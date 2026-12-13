// M4 acceptance (build.md section 15): "Issue works in airplane mode and syncs later".
import { execSync } from "node:child_process";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test, type APIRequestContext } from "@playwright/test";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");          // sonasetu/
const API = "http://localhost:8000";
const SHOTS = path.join(ROOT, "apps/web/e2e/screens");

async function newDraft(request: APIRequestContext) {
  const shops = await (await request.get(`${API}/api/shops`)).json();
  const shop = shops.find((s: { name: string }) => s.name.startsWith("Test Bench"));
  expect(shop, "run the demo seed: python -m data.synth.generate").toBeTruthy();
  const karigars = await (await request.get(`${API}/api/shops/${shop.id}/karigars`)).json();
  const res = await request.post(`${API}/api/orders`, {
    data: { shop_id: shop.id, karigar_id: karigars[0].id, process: "filigree", design: "E2E test bangle", pieces: 1 },
  });
  expect(res.status()).toBe(201);
  return { shop, order: await res.json() };
}

test("issue gold offline, then sync when back online", async ({ page, context, request }) => {
  const { shop, order } = await newDraft(request);
  // a photo of a scale showing 12.345 g with this order's QR card beside it
  const photo = execSync(`docker compose exec -T api python -m data.synth.issue_photo --code ${order.code} --reading 12.345`,
    { cwd: ROOT }).toString().trim();

  // sign in while online (the service worker installs and caches the app and the shop's data)
  await page.goto("/login");
  await page.getByTestId("role-jeweller").click();
  await page.getByRole("button", { name: "Send code" }).click();
  await page.getByTestId("otp-continue").click();
  await page.getByTestId("shop-option").filter({ hasText: "Test Bench" }).click();
  await expect(page.getByTestId("gold-out")).toBeVisible();
  await expect(page.getByTestId(`order-${order.code}`)).toBeVisible();
  await page.evaluate(async () => { await navigator.serviceWorker.ready; });
  await page.reload();                                           // now controlled by the service worker
  await expect(page.getByTestId(`order-${order.code}`)).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/1-home.png`, fullPage: true });

  // airplane mode
  await context.setOffline(true);
  await page.goto(`/j/issue?order=${order.code}`);
  await expect(page.getByTestId("offline-badge")).toBeVisible();
  await page.getByTestId("order-next").click();
  await page.getByTestId("gallery-input").setInputFiles(path.join(ROOT, photo));
  await expect(page.getByTestId("reading-manual")).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/2-reading-offline.png`, fullPage: true });
  await page.getByTestId("reading-input").fill("12.345");
  await page.getByTestId("reading-next").click();
  await expect(page.getByText("seen in photo ✓")).toBeVisible();   // QR checked on the phone, offline
  await page.screenshot({ path: `${SHOTS}/3-seal.png`, fullPage: true });
  await page.getByTestId("seal").click();
  await expect(page.getByTestId("receipt")).toHaveAttribute("data-status", "pending");
  await expect(page.getByTestId("sync-chip")).toHaveAttribute("data-pending", "1");
  await page.screenshot({ path: `${SHOTS}/4-saved-offline.png`, fullPage: true });

  // nothing has reached the server yet
  let o = await (await request.get(`${API}/api/orders/${order.code}`)).json();
  expect(o.status).toBe("draft");
  expect(o.ledger_entry_count).toBe(0);

  // back online: the outbox syncs by itself and the hash comes back
  await context.setOffline(false);
  await expect(page.getByTestId("receipt")).toHaveAttribute("data-status", "synced", { timeout: 45_000 });
  await expect(page.getByTestId("entry-hash")).toBeVisible();
  await expect(page.getByTestId("sync-chip")).toHaveAttribute("data-pending", "0");
  await page.waitForTimeout(1500);                                 // let the hash finish decrypting
  await page.screenshot({ path: `${SHOTS}/5-sealed.png`, fullPage: true });

  o = await (await request.get(`${API}/api/orders/${order.code}`)).json();
  expect(o.status).toBe("issued");
  expect(o.ledger_entry_count).toBe(1);
  expect(o.balance.issued).toBe(11308);                            // 12.345 g x 916 = 11.308 g fine
  const verify = await (await request.get(`${API}/api/ledger/${shop.id}/verify`)).json();
  expect(verify.ok).toBe(true);
  const entries = await (await request.get(`${API}/api/ledger/${shop.id}/entries`)).json();
  const mine = entries.find((e: { order_id: string }) => e.order_id === order.id);
  expect(mine.photo_id).toBeTruthy();                              // the photo was uploaded on sync
  await expect(page.getByTestId("entry-hash")).toContainText(mine.hash.slice(0, 8));

  // M5: sealing made the Rule 55 delivery challan, and the receipt links to it
  const challans = await (await request.get(`${API}/api/challans?shop_id=${shop.id}&order_code=${order.code}`)).json();
  expect(challans).toHaveLength(1);
  expect(challans[0].direction).toBe("out");
  expect(challans[0].missing).toEqual([]);
  await expect(page.getByTestId("receipt-challan")).toContainText(challans[0].number);
  const pdf = await request.get(`${API}${challans[0].pdf_url}`);
  expect(pdf.headers()["content-type"]).toContain("application/pdf");
});
