// M12 acceptance (build.md section 15): "Phone scan of QR shows 'Signature valid'; changed payload shows invalid".
// The Test Bench karigar switches on what to share and signs a passport; the QR's link opens on a phone, where the
// browser checks the Ed25519 signature against the public key; changing a number in the signed text makes it invalid.
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const API = "http://localhost:8000";

test("passport QR opens on a phone as 'Signature valid'; a changed number shows invalid", async ({ page, request }) => {
  const shops = await (await request.get(`${API}/api/shops`)).json();
  const shop = shops.find((s: { name: string }) => s.name.startsWith("Test Bench"));
  const karigar = (await (await request.get(`${API}/api/shops/${shop.id}/karigars`)).json())[0];

  await page.goto(`/passport/${karigar.id}`);
  await expect(page.getByTestId("passport-card")).toContainText("Test Karigar");
  for (const k of ["share_volume", "share_ontime"]) {
    const sw = page.getByTestId(`consent-${k}`);
    if ((await sw.getAttribute("aria-checked")) !== "true") await sw.click();
    await expect(sw).toHaveAttribute("aria-checked", "true");
  }
  const wastage = page.getByTestId("consent-share_wastage");
  if ((await wastage.getAttribute("aria-checked")) === "true") await wastage.click();
  await expect(wastage).toHaveAttribute("aria-checked", "false");

  await page.getByTestId("share").click();
  const qr = page.getByTestId("share-qr");
  await expect(qr).toBeVisible();
  const url = (await qr.getAttribute("data-url"))!;
  expect(url).toMatch(/\/verify\/[\w-]+$/);
  await expect(qr.locator("svg")).toBeVisible();                                  // the QR encodes this link

  await page.goto(url);                                                            // what the phone opens on scanning
  const status = page.getByTestId("verify-status");
  await expect(status).toHaveAttribute("data-valid", "true");
  await expect(status).toContainText("Signature valid");
  await expect(page.getByTestId("verify-summary")).toContainText("Returned on time");
  await expect(page.getByTestId("verify-summary")).not.toContainText("gold loss");  // not consented
  await page.waitForTimeout(900);                                                  // the seal stamps on
  expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0);
  await page.screenshot({ path: path.join(ROOT, "apps/web/e2e/screens/passport-valid.png"), fullPage: true });

  await page.getByTestId("tamper").click();
  await expect(status).toHaveAttribute("data-valid", "false");
  await expect(status).toContainText("Signature invalid");
  await page.screenshot({ path: path.join(ROOT, "apps/web/e2e/screens/passport-invalid.png"), fullPage: true });
  await page.getByTestId("untamper").click();
  await expect(status).toHaveAttribute("data-valid", "true");
});
