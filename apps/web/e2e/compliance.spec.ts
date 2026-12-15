// M5 (build.md section 15): challans and the ITC-04 export on /j/compliance.
import { expect, test } from "@playwright/test";

const API = "http://localhost:8000";

test("compliance page lists challans and exports ITC-04", async ({ page, request }) => {
  const shops = await (await request.get(`${API}/api/shops`)).json();
  const shop = shops.find((s: { name: string }) => s.name.startsWith("Swarnarekha"));
  expect(shop, "run the demo seed: python -m data.synth.generate").toBeTruthy();

  await page.goto("/login");
  await page.getByTestId("role-jeweller").click();
  await page.getByRole("button", { name: "Send code" }).click();
  await page.getByTestId("otp-continue").click();
  await page.getByTestId("shop-option").filter({ hasText: "Swarnarekha" }).click();
  await expect(page.getByTestId("gold-out")).toBeVisible();

  await page.getByRole("link", { name: /GST/ }).first().click();
  await expect(page).toHaveURL(/\/j\/compliance/);
  await expect(page.getByTestId("period-hero")).toBeVisible();
  await expect(page.getByTestId("due-chip")).toContainText("ITC-04");

  // A-1042's two challans: sent out (DC/..../00001) and the return (DC/..../00002)
  await page.getByRole("tab", { name: "Full year" }).click();
  const rows = page.getByTestId("challan-row");
  await expect(rows.filter({ hasText: "A-1042" })).toHaveCount(2);
  await expect(page.getByTestId("itc04").locator("thead")).toContainText("Challan Number");
  const firstChallan = rows.first();
  await firstChallan.scrollIntoViewIfNeeded();
  await firstChallan.getByRole("button", { name: "Check" }).click();
  await expect(firstChallan.getByText(/Compliance passed|compliance issue/i)).toBeVisible();
  // the agent's words: reminders cite their rule from the knowledge base, and the run says which mode answered
  const detail = firstChallan.getByTestId("compliance-check");
  await expect(detail.getByTestId("compliance-reminders")).toContainText("ITC04");
  await expect(detail.getByTestId("compliance-mode")).toHaveText(/Lyzr live|fallback|replay/);

  // the zip download is the GSTN-ready export
  const [download] = await Promise.all([page.waitForEvent("download"), page.getByTestId("itc04-zip").click()]);
  expect(download.suggestedFilename()).toMatch(/^ITC-04_FY_\d\d-\d\d\.zip$/);

  // the order card shows its own challans
  await page.goto("/j/orders/A-1042");
  await expect(page.getByTestId("order-challans").getByTestId("challan-row")).toHaveCount(2);
});
