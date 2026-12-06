// Records short 390 px screen videos of the share-to-check and "asked to receive money" flows
// in the browser build (mocked gateway, synthetic data). Usage: node scripts/record-client-flows.mjs <out-dir>
import { chromium } from "@playwright/test";
import { mkdir, rename, readdir, rm } from "node:fs/promises";
import path from "node:path";
import { mock, signIn } from "./capture-client-screens.mjs";

const out = path.resolve(process.argv[2] ?? "../docs/screenshots/final");
const tmp = path.join(out, ".video-tmp");
await mkdir(tmp, { recursive: true });
const browser = await chromium.launch({ channel: process.env.PLAYWRIGHT_CHANNEL ?? "chrome" });

async function record(name, lang, run) {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 }, recordVideo: { dir: tmp, size: { width: 390, height: 844 } } });
  const page = await context.newPage();
  await mock(page);
  await signIn(page, lang);
  await page.waitForTimeout(800);
  await run(page);
  await page.waitForTimeout(1500);
  const video = page.video();
  await context.close();
  await rename(await video.path(), path.join(out, name));
  console.log("saved", name);
}

const share = (page, detail) => page.evaluate((d) => window.dispatchEvent(new CustomEvent("qadam-share", { detail: d })), detail);
const smooth = async (page, y) => { await page.mouse.wheel(0, y); await page.waitForTimeout(700); };

await record("share-check-ru.webm", "ru", async (page) => {
  await share(page, { kind: "text", text: "Здравствуйте, это служба безопасности банка. Срочно переведите деньги на безопасный счёт и никому не говорите код из SMS." });
  await page.locator(".verdict-title").waitFor();
  await page.waitForTimeout(2200);
  await smooth(page, 400);
  await smooth(page, 400);
  await page.waitForTimeout(800);
  await smooth(page, -800);
  // A screenshot shared from the gallery: text is read on the phone, then the same check runs.
  await page.evaluate(async () => {
    const c = document.createElement("canvas"); c.width = 900; c.height = 420;
    const g = c.getContext("2d");
    g.fillStyle = "#e7ffdb"; g.fillRect(0, 0, c.width, c.height);
    g.fillStyle = "#111"; g.font = "38px Arial";
    ["Мама, срочно переведи деньги,", "я потом всё объясню.", "Никому не говори!"].forEach((l, i) => g.fillText(l, 30, 90 + i * 70));
    const blob = await new Promise((r) => c.toBlob(r, "image/png"));
    window.dispatchEvent(new CustomEvent("qadam-share", { detail: { kind: "image", file: new File([blob], "chat.png", { type: "image/png" }) } }));
  });
  await page.locator(".shared-note").filter({ hasText: "Скриншот" }).waitFor({ timeout: 90000 });
  await page.locator(".verdict-title").waitFor();
  await page.waitForTimeout(2500);
});

await record("mule-self-report-ru.webm", "ru", async (page) => {
  await page.locator("[data-nav=safety]").click();
  await page.waitForTimeout(700);
  await page.locator("[data-action=mule]").first().scrollIntoViewIfNeeded();
  await page.waitForTimeout(500);
  await page.locator("[data-action=mule]").first().click();
  await page.waitForTimeout(1000);
  for (let i = 0; i < 4; i++) {
    await page.locator(".mule-question").nth(i).getByText(i < 2 ? "Да" : "Нет", { exact: true }).click();
    await page.waitForTimeout(450);
  }
  await page.locator("#mule-form [type=submit]").scrollIntoViewIfNeeded();
  await page.waitForTimeout(900);
  await page.locator("#mule-form [type=submit]").click();
  await page.waitForTimeout(900);
  await page.locator(".mule-payment").filter({ hasText: "Ерлан" }).locator("input").check();
  await page.waitForTimeout(900);
  await page.locator("[data-action=mule-freeze]").click();
  await page.locator(".mule-receipt").waitFor();
  await page.waitForTimeout(2000);
  await smooth(page, 500);
  await page.waitForTimeout(1200);
});

await browser.close();
for (const f of await readdir(tmp)) await rm(path.join(tmp, f));
await rm(tmp, { recursive: true });
