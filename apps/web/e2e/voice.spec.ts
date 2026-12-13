// M6 (build.md section 15): a karigar's note in Bengali -> numbers by code -> Voice Intent Agent -> reply.
import { expect, test } from "@playwright/test";

test("a typed Bengali voice note is understood and checked against the ledger", async ({ page }) => {
  await page.goto("/login");
  await page.getByTestId("role-jeweller").click();
  await page.getByRole("button", { name: "Send code" }).click();
  await page.getByTestId("otp-continue").click();
  await page.getByTestId("shop-option").filter({ hasText: "Swarnarekha" }).click();
  await expect(page.getByTestId("gold-out")).toBeVisible();

  await page.getByRole("link", { name: /Voice/ }).first().click();
  await expect(page).toHaveURL(/\/j\/voice/);
  await expect(page.getByTestId("speech-status")).toBeVisible();

  await page.getByTestId("voice-text").fill("A-1042-এর সোনা উনিশ দশমিক নয়শো সাত গ্রাম পেয়েছি, ঠিক আছে।");
  await page.getByTestId("voice-send").click();
  const pipe = page.getByTestId("voice-pipeline");
  await expect(pipe).toBeVisible({ timeout: 30_000 });
  await expect(pipe).toHaveAttribute("data-intent", "confirm_weight");
  expect(["live", "fallback"]).toContain(await pipe.getAttribute("data-mode"));   // never hidden which one ran
  await expect(page.getByTestId("voice-reply")).toContainText("19.907");
  await expect(page.getByTestId("voice-ledger-check")).toContainText("Matches the ledger");

  // the acceptance-set recorder is there, and recording stays off until the speaker consents
  await expect(page.getByTestId("voice-collect")).toBeVisible();
  await expect(page.getByRole("button", { name: "Record hi-01" })).toBeDisabled();
  await page.getByTestId("voice-consent").check();
  await expect(page.getByRole("button", { name: "Record hi-01" })).toBeEnabled();
});
