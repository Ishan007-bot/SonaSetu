// Visual check: scroll the story page like a person would and capture frames.
//   node scripts/shots.mjs <outDir> [desktop|phone] [path]
import { chromium, devices } from "@playwright/test";
const [out = "shots", kind = "desktop", rel = "", steps = "14"] = process.argv.slice(2);
const browser = await chromium.launch();
const ctx = await browser.newContext(kind === "phone" ? { ...devices["Pixel 7"] } : { viewport: { width: 1440, height: 900 } });
const page = await ctx.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
await page.goto(`http://localhost:5173/${rel.replace(/^\//, "")}`, { waitUntil: "networkidle" });
await page.waitForTimeout(3500);
await page.screenshot({ path: `${out}/${kind}-00.png` });
for (let i = 1; i <= Number(steps); i++) {
  if (kind === "phone") await page.evaluate(() => window.scrollBy(0, window.innerHeight * 0.9));
  else await page.mouse.wheel(0, 800);
  await page.waitForTimeout(1300);
  await page.screenshot({ path: `${out}/${kind}-${String(i).padStart(2, "0")}.png` });
}
console.log("errors:", errors.length ? errors.slice(0, 8).join("\n") : "none");
await browser.close();
