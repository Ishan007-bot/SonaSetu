// M13 acceptance (build.md section 15): "results.json drives the metrics tab".
// The tab must show exactly the rows the API builds from ml/eval/results.json, value for value, with each target's
// status and data source; nothing on it is typed by hand.
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const API = "http://localhost:8000";

test("the Control Room Metrics tab shows results.json, row for row", async ({ page, request }) => {
  const m = await (await request.get(`${API}/api/control-room/metrics`)).json();
  expect(m.source).toBe("ml/eval/results.json");
  expect(m.rows.length).toBeGreaterThanOrEqual(7);
  const shops = await (await request.get(`${API}/api/shops`)).json();
  const shop = shops.find((s: { name: string }) => s.name.startsWith("Test Bench"));

  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`/control?shop=${shop.id}&tab=metrics`);
  await expect(page.getByTestId("metrics")).toBeVisible();
  for (const r of m.rows) {
    const card = page.getByTestId(`metric-${r.key}`);
    await expect(card).toHaveAttribute("data-status", r.status);
    await expect(card.getByTestId("metric-value")).toHaveText(r.value ?? "–");
    await expect(card).toContainText(r.source);
  }
  await expect(page.getByTestId("metric-agent_closure")).toBeVisible();
  await expect(page.getByTestId("agent-eval")).toContainText("Weight mismatch");
  await page.waitForTimeout(1200);
  await page.screenshot({ path: path.join(ROOT, "apps/web/e2e/screens/metrics.png"), fullPage: true });
  await page.getByTestId("tab-live").click();
  await expect(page.getByTestId("kpis")).toBeVisible();
});
