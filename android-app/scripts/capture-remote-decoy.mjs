// Captures the remote-control decoy screens at 390 px from a mocked gateway (synthetic data):
//  20 — what the person controlling the phone sees: an ordinary "sent" receipt;
//  21 — what the client sees once the remote session is over.
// Usage: node scripts/capture-remote-decoy.mjs <out-dir> [ru|kk ...]   (needs `npm run preview`)
import { chromium } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import path from "node:path";
import { mock, signIn } from "./capture-client-screens.mjs";

const out = path.resolve(process.argv[2] ?? "../docs/screenshots/final/after");
const langs = process.argv.slice(3).length ? process.argv.slice(3) : ["ru", "kk"];
const id = "ffffffff-ffff-4fff-8fff-ffffffffffff";
const now = new Date().toISOString();
const sent = {
  transaction_id: id, status: "approved", amount: "120000.00", currency: "KZT", risk_score: 0, reasons: [], reasons_ru: [], reasons_kk: [],
  headline_ru: "Перевод выполнен", headline_kk: "Аударым орындалды", created_at: now, updated_at: now, cooling_off_until: null,
  recipient: { id: "r", display_name: "Ерболат Н.", iban_masked: "KZ•• •••• 7731" }, context: {},
};
const told = {
  revealed: [{ transaction_id: id, amount: "120000.00", created_at: now }],
  message_kk: "Телефоныңызды басқа біреу басқарып тұрды. Шотыңыздан ақша шыққан жоқ. Қашықтан басқару қолданбасын жойыңыз және ешкімге кодтарыңызды айтпаңыз.",
  message_ru: "Кто-то управлял вашим телефоном. Деньги с вашего счёта не ушли. Удалите программу удалённого доступа и никому не сообщайте коды.",
};

async function shot(page, file) {
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(300);
  await page.screenshot({ path: file, animations: "disabled" });
  console.log("saved", path.relative(process.cwd(), file));
}

async function open(browser, lang, state) {
  const page = await browser.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
  await mock(page, state);
  await page.route("https://wallet.test/mobile/v1/**", async (route) => {
    const p = new URL(route.request().url()).pathname.slice(11);
    if (p === "protection/remote-session/ended")
      return route.fulfill({ json: state.reveal ? told : { revealed: [], message_kk: null, message_ru: null } });
    if (p === `api/transfers/${id}`) return route.fulfill({ json: sent });
    if (p === "wallet/operations")
      return route.fulfill({ json: { items: [{ transaction_id: id, counterparty: "Ерболат Н.", amount: "120000", status: "approved", direction: "outgoing", created_at: now }] } });
    if (p === `protection/${id}/packet`) return route.fulfill({ json: { transaction_id: id, items: [], reports: [] } });
    if (p === `wallet/transfers/${id}/receipt`) return route.fulfill({ status: 404, json: { detail: "receipt_not_found" } });
    return route.fallback();
  });
  await signIn(page, lang);
  return page;
}

await mkdir(out, { recursive: true });
const browser = await chromium.launch({ channel: process.env.PLAYWRIGHT_CHANNEL ?? "chrome" });
for (const lang of langs) {
  const watcher = await open(browser, lang, { reveal: false });
  await watcher.locator(`[data-detail="${id}"]`).first().click();
  await watcher.locator(".receipt").waitFor();
  await shot(watcher, path.join(out, `20-decoy-receipt-${lang}.png`));
  await watcher.close();
  const client = await open(browser, lang, { reveal: true });
  await client.locator(".decoy-reveal").waitFor();
  await shot(client, path.join(out, `21-decoy-truth-${lang}.png`));
  await client.locator('[data-action="decoy-ok"]').click();
  await client.locator(".decoy-reveal").waitFor({ state: "detached" });
  await client.close();
}
await browser.close();
