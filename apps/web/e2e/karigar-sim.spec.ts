// M8 acceptance (build.md 15): "Voice 'haan' in Bengali confirms the entry and a voice receipt plays".
// Gold is issued through the API; the Order Agent's notice reaches the karigar phone over the live stream;
// the karigar says "হ্যাঁ"; the ISSUE entry is confirmed and the receipt is spoken. Without a Sarvam key the
// receipt is spoken by the device voice, which this test records instead of playing.
import { expect, test, type APIRequestContext, type Page } from "@playwright/test";

const API = "http://localhost:8000";

// a fake microphone for the hold-to-record test (Chrome plays a beep into it)
test.use({ permissions: ["microphone"], launchOptions: { args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] } });

async function issuedOrder(request: APIRequestContext, design: string) {
  const shops = await (await request.get(`${API}/api/shops`)).json();
  const shop = shops.find((s: { name: string }) => s.name.startsWith("Test Bench"));
  expect(shop, "the e2e test shop exists (created by the issue tests)").toBeTruthy();
  const k = (await (await request.get(`${API}/api/shops/${shop.id}/karigars`)).json())[0];
  const due = new Date(Date.now() + 6 * 864e5).toISOString().slice(0, 10);
  const order = await (await request.post(`${API}/api/orders`, { data: {
    shop_id: shop.id, karigar_id: k.id, process: "filigree", design, due_date: due, occasion_date: due } })).json();
  const r = await request.post(`${API}/api/orders/${order.code}/issue`, { data: {
    client_uuid: crypto.randomUUID(), client_created_at: new Date().toISOString(), gross_mg: 18235, purity_ppt: 916 } });
  expect(r.ok()).toBeTruthy();
  return { shop, k, code: order.code as string };
}

async function recordSpeech(page: Page) {
  await page.addInitScript(() => {
    const w = window as unknown as { __spoken: { text: string; lang: string }[] };
    w.__spoken = [];
    if (!("speechSynthesis" in window)) return;
    window.speechSynthesis.speak = (u: SpeechSynthesisUtterance) => {
      w.__spoken.push({ text: u.text, lang: u.lang });
      setTimeout(() => u.onend?.(new Event("end") as SpeechSynthesisEvent), 300);
    };
    // with a Sarvam key the receipt is server audio: note it was played instead of playing it
    HTMLMediaElement.prototype.play = function (this: HTMLMediaElement) {
      w.__spoken.push({ text: "", lang: "audio:" + this.src });
      setTimeout(() => this.onended?.(new Event("ended")), 300);
      return Promise.resolve();
    };
  });
}

async function openPhone(page: Page, shopId: string, karigarId: string, code: string) {
  await page.goto(`/k-sim?shop=${shopId}&k=${karigarId}`);
  // the notice is sent by the Order Agent (Lyzr live or the rule fallback) and arrives over the stream
  await expect(page.getByTestId("waiting-banner")).toContainText(code, { timeout: 60_000 });
  await expect(page.getByTestId("bubble-out").filter({ hasText: code }).last()).toContainText("18.235");
}

test("a Bengali 'হ্যাঁ' confirms the issue and the receipt is spoken", async ({ page, request }) => {
  await recordSpeech(page);
  const { shop, k, code } = await issuedOrder(request, "E2E karigar sim");
  await openPhone(page, shop.id, k.id, code);

  await page.getByTestId("sample-bn-yes").click();
  const receipt = page.locator('[data-testid="bubble-out"][data-template="confirm_receipt"]').filter({ hasText: code });
  await expect(receipt).toBeVisible({ timeout: 30_000 });
  await expect(receipt.getByTestId("sealed")).toContainText("Confirmed in the ledger");
  await expect(page.getByTestId("waiting-banner")).toHaveCount(0);
  // the receipt plays: Sarvam's audio when the server has a key, otherwise the device's Bengali voice
  const spoken = () => page.evaluate(() => (window as unknown as { __spoken: { text: string; lang: string }[] }).__spoken);
  await expect.poll(async () => (await spoken()).some((s) => (s.lang === "bn-IN" && s.text.includes(code)) || s.lang.startsWith("audio:")),
    { timeout: 15_000 }).toBe(true);

  const detail = await (await request.get(`${API}/api/orders/${code}`)).json();
  expect(detail.karigar_confirmation.status).toBe("confirmed");
});

test.describe("hold-to-record", () => {
  test("a recorded voice note with no server speech asks what was said, then confirms", async ({ page, request }) => {
    await recordSpeech(page);
    const { shop, k, code } = await issuedOrder(request, "E2E karigar voice");
    await openPhone(page, shop.id, k.id, code);

    await page.getByTestId("sim-mic").dispatchEvent("pointerdown");
    await expect(page.getByTestId("recording")).toBeVisible();
    await page.waitForTimeout(1800);
    await page.getByRole("button", { name: "Send voice note" }).click();

    const ask = page.getByTestId("need-transcript");
    await expect(ask).toBeVisible({ timeout: 30_000 });           // no Sarvam key and no recogniser in headless Chrome
    await ask.locator("input").fill("হ্যাঁ");
    await ask.getByRole("button", { name: "Send" }).click();

    const note = page.getByTestId("bubble-in").last();
    await expect(note).toContainText("heard by this phone");     // Sarvam heard only the test beep, so the typed words are used
    await note.getByTestId("toggle-transcript").click();
    await expect(note).toContainText("হ্যাঁ");
    await expect(page.locator('[data-testid="bubble-out"][data-template="confirm_receipt"]').filter({ hasText: code })).toBeVisible();
  });
});
