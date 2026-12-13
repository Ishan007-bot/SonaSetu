// Visual check of the jeweller app: node scripts/app-shots.mjs <outDir> [desktop|phone]
import { chromium, devices } from "@playwright/test";
const [out = "shots", kind = "desktop"] = process.argv.slice(2);
const browser = await chromium.launch();
const ctx = await browser.newContext(kind === "phone" ? { ...devices["Pixel 7"] } : { viewport: { width: 1440, height: 900 } });
const page = await ctx.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
const base = "http://localhost:5173";
const snap = async (name, wait = 2500) => { await page.waitForTimeout(wait); await page.screenshot({ path: `${out}/${kind}-${name}.png` }); };
await page.goto(`${base}/login`); await snap("login");
await page.getByTestId("role-jeweller").click();
await page.getByRole("button", { name: "Send code" }).click();
await page.getByTestId("otp-continue").click();
await page.getByTestId("shop-option").filter({ hasText: "Swarnarekha" }).click();
await snap("home", 3500);
await page.mouse.wheel(0, 900); await snap("home-2", 1800);
try { await page.getByRole("tab", { name: /With karigars/ }).click({ timeout: 4000 }); await snap("home-filter", 1500); } catch { console.log("filter click skipped"); }
await page.goto(`${base}/j/issue?order=A-1043`); await snap("issue", 2500);
await page.goto(`${base}/j/orders/A-1042`); await snap("order", 3000);
await page.mouse.wheel(0, 900); await snap("order-2", 1800);
await page.goto(`${base}/j/compliance`); await snap("compliance", 3500);
await page.mouse.wheel(0, 800); await snap("compliance-2", 1800);
await page.mouse.wheel(0, 1000); await snap("compliance-3", 1800);
const over = await page.evaluate(() => { return window.innerWidth - document.documentElement.clientWidth + (document.documentElement.scrollWidth - window.innerWidth) + (window.visualViewport ? Math.round(window.innerWidth - window.visualViewport.width) : 0); });
console.log("page too wide by px:", over);
console.log("errors:", errors.length ? errors.join("\n") : "none");
await browser.close();
