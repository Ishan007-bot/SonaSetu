// The camera path of Issue gold, online: live QR check in the viewfinder, guide box mapped to the
// photo, both scale readers agreeing, seal, hash back. Chromium's fake camera plays a demo photo
// (a scale showing 19.907 g with the order card beside it).
import { execSync } from "node:child_process";
import { copyFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { expect, test } from "@playwright/test";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../..");
const API = "http://localhost:8000";
const SHOTS = path.join(ROOT, "apps/web/e2e/screens");

// runs when the file loads, before the browser starts: the fake camera needs the file at launch
const [CODE, PHOTO] = execSync("docker compose exec -T api python -m data.synth.issue_photo --new-draft --reading 19.907",
  { cwd: ROOT }).toString().trim().split(" ");
const MJPEG = path.join(ROOT, "data/synth/issue_photos/camera.mjpeg");   // MJPEG = JPEG frames back to back
copyFileSync(path.join(ROOT, PHOTO), MJPEG);

test.use({
  permissions: ["camera"],
  launchOptions: {
    args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream", `--use-file-for-fake-video-capture=${MJPEG}`],
  },
});

test("issue gold with the camera, online", async ({ page, request }) => {
  await page.goto("/login");
  await page.getByTestId("role-jeweller").click();
  await page.getByRole("button", { name: "Send code" }).click();
  await page.getByTestId("otp-continue").click();
  await page.getByTestId("shop-option").filter({ hasText: "Swarnarekha" }).click();
  await expect(page.getByTestId("gold-out")).toBeVisible();

  await page.goto(`/j/issue?order=${CODE}`);
  await page.getByTestId("order-next").click();
  await expect(page.getByTestId("qr-live")).toHaveText(/Order card seen/);     // live QR check
  await page.waitForTimeout(800);
  await page.screenshot({ path: `${SHOTS}/c1-camera.png` });
  await page.getByTestId("shutter").click();

  // both readers agree -> auto-accepted; otherwise the user types it (reader B is the weak one, M3)
  const agreed = page.getByTestId("reading-agreed"), manual = page.getByTestId("reading-manual");
  await expect(agreed.or(manual)).toBeVisible({ timeout: 30_000 });
  await page.waitForTimeout(1600);
  await page.screenshot({ path: `${SHOTS}/c2-reading.png` });
  const auto = await agreed.isVisible();
  test.info().annotations.push({ type: "reading", description: auto ? "both readers agreed" : "manual (readers disagreed)" });
  if (!auto) {
    await expect(page.getByText("A: 19.907")).toBeVisible();                   // reader A read it right
    await page.getByTestId("reading-input").fill("19.907");
  }
  await page.getByTestId("reading-next").click();
  await expect(page.getByText(auto ? "both readers agree" : "typed by you")).toBeVisible();
  await page.waitForTimeout(900);
  await page.screenshot({ path: `${SHOTS}/c3-seal.png` });
  await page.getByTestId("seal").click();
  await expect(page.getByTestId("receipt")).toHaveAttribute("data-status", "synced", { timeout: 30_000 });
  await page.waitForTimeout(2500);
  await page.screenshot({ path: `${SHOTS}/c4-sealed.png` });

  const o = await (await request.get(`${API}/api/orders/${CODE}`)).json();
  expect(o.status).toBe("issued");
  expect(o.balance.issued).toBe(18235);                                        // the deck's A-1042 numbers
  const entries = await (await request.get(`${API}/api/ledger/${o.shop_id}/entries`)).json();
  const mine = entries.find((e: { order_id: string }) => e.order_id === o.id);
  expect(mine.photo_id).toBeTruthy();
  expect(mine.client_uuid).toBeTruthy();
});
