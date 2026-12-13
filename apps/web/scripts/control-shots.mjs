// Visual + live check of the Control Room: node scripts/control-shots.mjs <outDir> [desktop|phone]
// Needs the API and the dev server. ADMIN_KEY in the environment unlocks the tamper demo.
import { chromium, devices } from "@playwright/test";
const [out = "shots", kind = "desktop"] = process.argv.slice(2);
const base = "http://localhost:5173";
const api = (p, init) => fetch(`http://localhost:8000${p}`, init).then((r) => r.json());
const shop = (await api("/api/shops")).find((s) => s.name.startsWith("Test Bench"));
const k = (await api(`/api/shops/${shop.id}/karigars`))[0];
const due = new Date(Date.now() + 6 * 864e5).toISOString().slice(0, 10);
const order = await api("/api/orders", { method: "POST", headers: { "Content-Type": "application/json" },
  body: JSON.stringify({ shop_id: shop.id, karigar_id: k.id, process: "filigree", design: "Control Room check", due_date: due, occasion_date: due }) });
console.log("new draft:", order.code);

const browser = await chromium.launch();
const ctx = await browser.newContext(kind === "phone" ? { ...devices["Pixel 7"] } : { viewport: { width: 1600, height: 1000 } });
const page = await ctx.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
await page.goto(`${base}/control?shop=${shop.id}`);
await page.getByTestId("live").and(page.locator('[data-state="live"]')).waitFor({ timeout: 15000 });
await page.waitForTimeout(2500);
await page.screenshot({ path: `${out}/${kind}-control.png`, fullPage: kind === "phone" });

const t0 = Date.now();
await page.getByTestId("demo-issue").locator("select").selectOption(order.code);
await page.getByTestId("demo-issue-go").click();
const detail = page.getByTestId("run-detail").filter({ hasText: order.code }).filter({ hasText: "Gold issued" });
await detail.locator('[data-tool="send_message"]').waitFor({ timeout: 60000 });
console.log("send_message visible after", ((Date.now() - t0) / 1000).toFixed(1), "s");
await detail.getByTestId("run-summary").waitFor({ timeout: 60000 });
const tools = await detail.locator(".step").evaluateAll((els) => els.map((e) => e.dataset.tool));
console.log("trace:", tools.join(" -> "), "| mode:", await detail.locator("[data-mode]").first().getAttribute("data-mode"));
console.log("message:", await detail.getByTestId("step-message").first().innerText());
await page.waitForTimeout(1800);
await page.screenshot({ path: `${out}/${kind}-control-run.png`, fullPage: kind === "phone" });

if (process.env.ADMIN_KEY) {
  await page.getByRole("button", { name: "Admin" }).click();
  await page.getByLabel("Admin key").fill(process.env.ADMIN_KEY);
  await page.getByRole("button", { name: "Unlock" }).click();
  await page.getByTestId("tamper").click();
  await page.getByTestId("verify-chip").filter({ hasText: "Broken" }).waitFor({ timeout: 15000 });
  console.log("after tamper:", await page.getByTestId("verify-chip").innerText());
  await page.waitForTimeout(1200);
  await page.getByTestId("chain").screenshot({ path: `${out}/${kind}-control-tamper.png` });
  await page.getByTestId("restore").click();
  await page.getByTestId("verify-chip").filter({ hasText: "Verified" }).waitFor({ timeout: 15000 });
  console.log("after restore:", await page.getByTestId("verify-chip").innerText());
}
const wide = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
console.log("too wide by px:", wide, "errors:", errors.length ? errors.join("\n") : "none");
await browser.close();
