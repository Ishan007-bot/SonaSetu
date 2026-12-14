// M9 screenshots: the Receive return flow and the order card's wastage panel and timeline, laptop and phone.
// Usage: node scripts/return-shots.mjs <out-dir> <returned-order-code>   (needs `vite preview` on 4173)
import { chromium, devices } from "playwright";
const API = "http://localhost:8000", WEB = "http://localhost:4173", OUT = process.argv[2], DONE = process.argv[3];
const shops = await (await fetch(`${API}/api/shops`)).json();
const shop = shops.find((s) => s.name.startsWith("Test Bench"));
const k = (await (await fetch(`${API}/api/shops/${shop.id}/karigars`)).json())[0];
async function issued() {
  const order = await (await fetch(`${API}/api/orders`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({
    shop_id: shop.id, karigar_id: k.id, process: "filigree", design: "shots jhumka" }) })).json();
  await fetch(`${API}/api/orders/${order.code}/issue`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({
    client_uuid: crypto.randomUUID(), client_created_at: new Date().toISOString(), gross_mg: 20000, purity_ppt: 916, qr_token_seen: order.qr_token }) });
  return order;
}
const browser = await chromium.launch();
for (const [name, opts] of [["desktop", { viewport: { width: 1440, height: 900 } }], ["phone", devices["Pixel 7"]]]) {
  const order = await issued();
  const ctx = await browser.newContext(opts);
  const page = await ctx.newPage();
  const errs = [];
  page.on("pageerror", (e) => errs.push(e.message));
  page.on("console", (m) => m.type() === "error" && errs.push(m.text()));
  await page.goto(`${WEB}/login`);
  await page.getByTestId("role-jeweller").click();
  await page.getByRole("button", { name: "Send code" }).click();
  await page.getByTestId("otp-continue").click();
  await page.getByTestId("shop-option").filter({ hasText: "Test Bench" }).click();
  await page.getByTestId("gold-out").waitFor();
  // receive-return flow up to the preview (photo skipped: the gallery file from the e2e run)
  await page.goto(`${WEB}/j/return`);
  await page.getByTestId(`ret-${order.code}`).click();
  await page.waitForTimeout(700);
  await page.screenshot({ path: `${OUT}/${name}-r0-pick.png` });
  const ow = [];
  ow.push(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth));
  // the order card of an already returned order, scrolled through
  await page.goto(`${WEB}/j/orders/${DONE}`);
  await page.getByTestId("wastage-panel").waitFor();
  await page.getByTestId("wastage-panel").scrollIntoViewIfNeeded();
  await page.waitForTimeout(2600);
  await page.screenshot({ path: `${OUT}/${name}-r3-panel.png` });
  await page.getByTestId("explanation").scrollIntoViewIfNeeded();
  await page.waitForTimeout(2200);
  await page.screenshot({ path: `${OUT}/${name}-r4-explain.png` });
  await page.getByTestId("order-timeline").scrollIntoViewIfNeeded();
  await page.mouse.wheel(0, 900);
  await page.waitForTimeout(1800);
  await page.screenshot({ path: `${OUT}/${name}-r5-timeline.png` });
  ow.push(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth));
  console.log(name, "overflow-x", ow, "errors", errs.slice(0, 5));
  await ctx.close();
}
await browser.close();
