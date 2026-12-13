// M7 acceptance (build.md 15): an Issue event -> the Order Agent calls request_challan and send_message,
// visible live on the Control Room. Passes with Lyzr live or on the rule-based fallback; the mode chip says which.
import { expect, test } from "@playwright/test";

const API = "http://localhost:8000";

test("issuing gold shows the Order Agent's challan and message live", async ({ page, request }) => {
  const shops = await (await request.get(`${API}/api/shops`)).json();
  const shop = shops.find((s: { name: string }) => s.name.startsWith("Test Bench"));
  expect(shop, "the e2e test shop exists (created by the issue tests)").toBeTruthy();
  const k = (await (await request.get(`${API}/api/shops/${shop.id}/karigars`)).json())[0];
  const due = new Date(Date.now() + 6 * 864e5).toISOString().slice(0, 10);
  const order = await (await request.post(`${API}/api/orders`, { data: {
    shop_id: shop.id, karigar_id: k.id, process: "filigree", design: "E2E control room", due_date: due, occasion_date: due } })).json();

  await page.goto(`/control?shop=${shop.id}`);
  await expect(page.getByTestId("live")).toHaveAttribute("data-state", "live", { timeout: 15_000 });

  // issue from the Control Room's demo form; nothing else is clicked after this: the rest arrives over the stream
  await page.getByTestId("demo-issue").locator("select").selectOption(order.code);
  await page.getByTestId("demo-issue-go").click();
  const run = page.getByTestId("run-detail").filter({ hasText: order.code }).filter({ hasText: "Gold issued" });
  await expect(run.locator('[data-tool="request_challan"]')).toBeVisible({ timeout: 60_000 });
  await expect(run.locator('[data-tool="send_message"]')).toBeVisible({ timeout: 60_000 });
  await expect(run.getByTestId("step-message")).toContainText(order.code);
  await expect(run.getByTestId("step-message")).toContainText("12.345");      // the figure comes from the ledger
  expect(["live", "fallback", "replay"]).toContain(await run.locator("[data-mode]").first().getAttribute("data-mode"));
  await expect(page.getByTestId("chain").locator(".cblk").first()).toContainText(order.code, { timeout: 10_000 });
  await expect(page.getByTestId("verify-chip")).toContainText("Verified");
});
