// M10 screenshots: the Refiner page, laptop and phone. Reads the hero and misprint slips but never confirms them
// (the hero lot is the live demo moment and the ledger is append-only). Optional 3rd arg: a slip jpg to confirm.
// Usage: node scripts/refiner-shots.mjs <out-dir> [slip.jpg]   (needs `vite preview` on 4173 and the API)
import { chromium, devices } from "playwright";
const WEB = "http://localhost:4173", OUT = process.argv[2], SLIP = process.argv[3];
const browser = await chromium.launch();
for (const [name, opts] of [["desktop", { viewport: { width: 1440, height: 900 } }], ["phone", devices["Pixel 7"]]]) {
  const ctx = await browser.newContext(opts);
  const page = await ctx.newPage();
  const errs = [], ow = [];
  page.on("pageerror", (e) => errs.push(e.message));
  page.on("console", (m) => m.type() === "error" && errs.push(m.text()));
  const shot = async (n, full = false) => {
    ow.push(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth));
    await page.screenshot({ path: `${OUT}/${name}-${n}.png`, fullPage: full });
  };
  await page.goto(`${WEB}/refiner`);
  await page.getByTestId("sample-hero").waitFor();
  await page.waitForTimeout(1500);
  await shot("f0-pick", true);
  await page.getByTestId("sample-hero").click();
  await page.waitForTimeout(900);
  await shot("f1-reading");
  await page.getByTestId("slip-fields").waitFor({ timeout: 90_000 });
  await page.getByTestId("plan").waitFor();
  await page.waitForTimeout(1500);
  await shot("f2-check", true);
  await page.getByRole("button", { name: "Choose another slip" }).click();
  await page.getByTestId("sample-misprint").click();
  await page.getByTestId("slip-fields").waitFor({ timeout: 90_000 });
  await page.waitForTimeout(1500);
  await shot("f3-misprint", true);
  if (SLIP && name === "desktop") {
    await page.getByRole("button", { name: "Choose another slip" }).click();
    await page.getByTestId("slip-input").setInputFiles(SLIP);
    await page.getByTestId("slip-fields").waitFor({ timeout: 90_000 });
    await page.getByTestId("plan").waitFor();
    await page.getByTestId("confirm-lot").click();
    await page.waitForTimeout(1200);
    await shot("f4-pour-mid");
    await page.locator('[data-testid="pour"][data-done="true"]').waitFor({ timeout: 20_000 });
    await shot("f5-poured", true);
  }
  console.log(name, "overflow", ow.join(","), "errors", JSON.stringify(errs));
  await ctx.close();
}
await browser.close();
