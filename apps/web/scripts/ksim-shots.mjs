import { chromium, devices } from "playwright";
const API = "http://localhost:8000", WEB = "http://localhost:4173", OUT = process.argv[2];
const shops = await (await fetch(`${API}/api/shops`)).json();
const shop = shops.find((s) => s.name.startsWith("Test Bench"));
const k = (await (await fetch(`${API}/api/shops/${shop.id}/karigars`)).json())[0];
const due = new Date(Date.now() + 6 * 864e5).toISOString().slice(0, 10);
async function newOrder() {
const order = await (await fetch(`${API}/api/orders`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({
  shop_id: shop.id, karigar_id: k.id, process: "filigree", design: "shots", due_date: due, occasion_date: due }) })).json();
await fetch(`${API}/api/orders/${order.code}/issue`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({
  client_uuid: crypto.randomUUID(), client_created_at: new Date().toISOString(), gross_mg: 18235, purity_ppt: 916 }) });
return order;
}
const browser = await chromium.launch();
for (const [name, opts] of [["desktop", { viewport: { width: 1440, height: 900 } }], ["phone", devices["Pixel 7"]]]) {
  const order = await newOrder();
  const ctx = await browser.newContext(opts);
  const page = await ctx.newPage();
  const errs = [];
  page.on("pageerror", (e) => errs.push(e.message));
  page.on("console", (m) => m.type() === "error" && errs.push(m.text()));
  await page.goto(`${WEB}/k-sim?shop=${shop.id}&k=${k.id}`);
  await page.getByTestId("waiting-banner").filter({ hasText: order.code }).waitFor({ timeout: 60000 });
  await page.waitForTimeout(1200);
  await page.screenshot({ path: `${OUT}/${name}-1-notice.png` });
  if (name === "desktop") {
    await page.getByTestId("sample-bn-less").click();
    await page.locator('[data-testid="bubble-out"]').filter({ hasText: "19.800" }).last().waitFor({ timeout: 30000 });
    await page.getByTestId("sample-bn-yes").click();
    await page.locator('[data-template="dispute_logged"]').filter({ hasText: order.code }).waitFor({ timeout: 30000 });
  } else {
    await page.getByTestId("sample-bn-yes").click();
    await page.locator('[data-template="confirm_receipt"]').filter({ hasText: order.code }).waitFor({ timeout: 30000 });
  }
  await page.waitForTimeout(2200);
  await page.screenshot({ path: `${OUT}/${name}-2-after.png` });
  const w = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  console.log(name, "overflow-x", w, "errors", errs.slice(0, 5));
  await ctx.close();
}
await browser.close();
