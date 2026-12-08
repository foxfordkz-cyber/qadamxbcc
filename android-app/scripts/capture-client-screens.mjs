// Captures the client wallet screens at 390 px from a mocked gateway (no network, synthetic data).
// Usage: node scripts/capture-client-screens.mjs <out-dir> [ru|kk ...]
// Needs `npm run preview` (port 4173) or QADAM_PREVIEW_PORT.
import { chromium } from "@playwright/test";
import { mkdir } from "node:fs/promises";
import path from "node:path";

const out = path.resolve(process.argv[2] ?? "../docs/screenshots/final/after");
const langs = process.argv.slice(3).length ? process.argv.slice(3) : ["ru", "kk"];
const base = "http://127.0.0.1:" + (process.env.QADAM_PREVIEW_PORT ?? 4173);
const ids = ["aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb", "cccccccc-cccc-4ccc-8ccc-cccccccccccc"];
const now = Date.now();
const iso = (m) => new Date(now - m * 60000).toISOString();
const operations = [
  { transaction_id: ids[0], counterparty: "Арман Б.", amount: "150000", status: "cooling_off", direction: "outgoing", created_at: iso(3), server_time: new Date(now).toISOString(), cooling_until: new Date(now + 9 * 60000).toISOString(), cooling_off_until: new Date(now + 9 * 60000).toISOString(),
    reasons: [{ code: "NEW_RECIPIENT", reason_ru: "Новый получатель", reason_kk: "Жаңа алушы" }, { code: "ACTIVE_CALL", reason_ru: "Перевод во время звонка", reason_kk: "Қоңырау кезіндегі аударым" }], risk_score: 72 },
  { transaction_id: ids[1], counterparty: "Алия С.", amount: "12500", status: "approved", direction: "outgoing", created_at: iso(240) },
  { transaction_id: ids[2], counterparty: "Дана К.", amount: "85000", status: "approved", direction: "incoming", created_at: iso(60 * 26) },
];
const baseReasons = operations[0].reasons;
const incoming = [
  { original_id: ids[2], received_at: iso(60 * 26), amount: "85000.00", restricted_amount: "0.00", payer: { display_name: "Дана К.", iban_masked: "KZ•• •••• 4410" }, review_state: "none", can_appeal: false },
  { original_id: "dddddddd-dddd-4ddd-8ddd-dddddddddddd", received_at: iso(60 * 50), amount: "240000.00", restricted_amount: "0.00", payer: { display_name: "Ерлан Т.", iban_masked: "KZ•• •••• 7731" }, review_state: "none", can_appeal: false },
];

// Mirrors GET /mobile/v1/wallet/transfers/{id}/receipt for the paused transfer.
export function receipt(id) {
  const tx = operations.find((r) => r.transaction_id === id) ?? operations[0];
  return {
    receipt: { v: 1, issuer: "saq-bol", code: "Rc7Qm2Vx9LpT4sKd8NbWfA", operation: tx.transaction_id, amount: "150000.00", currency: "KZT", decision: "hold", decided_at: tx.created_at,
      reasons: tx.reasons.map((r) => r.code), outcome: "held", actor: "bank", resolution_code: null, resolved_at: null, record: "7f3a91c20b4e5d6a" + "0".repeat(48), key: "0123456789abcdef" },
    signature: "ab".repeat(64), public_key: "cd".repeat(32), record_short: "7F3A91C20B4E", check_path: "/r/Rc7Qm2Vx9LpT4sKd8NbWfA.7f3a91c20b4e",
    recipient: { display_name: tx.counterparty, iban_masked: "KZ•• •••• 0002" }, reasons: tx.reasons, resolution: null,
  };
}

export async function mock(page, state = {}) {
  operations[0].reasons = baseReasons;
  if (state.ownRule) operations[0].reasons = [{ code: "CLIENT_RULE_BREACH", reason_ru: "Этот перевод нарушает правило, которое вы задали сами. Оно стоит ради вашей защиты.", reason_kk: "Бұл аударым сіз белгілеген ережені бұзады. Ереже қауіпсіздігіңіз үшін тұр.", evidence: { rules: "max_new_recipient", limit: "100 000 ₸", amount: "150 000 ₸" } }, ...baseReasons];
  await page.route("https://wallet.test/**", async (route) => {
    const u = new URL(route.request().url());
    if (u.pathname === "/api/v1/demo/sessions") {
      (state.calls ||= []).push({ path: "demo", method: "POST", body: route.request().postDataJSON() });
      if (state.demo === false) return route.fulfill({ status: 404, json: { detail: "Not Found" } });
      return route.fulfill({ json: { token: "demo-session", subject: "00000000-0000-4000-8000-000000000001", role: "client", expires_in: 1800, demo: true, lang: "ru" } });
    }
    if (u.pathname === "/remote-access.mjs" && state.remote) {
      // The browser cannot see installed apps: stand in for the native plugin's answer.
      const original = await (await route.fetch({ url: base + u.pathname })).text();
      const body = original.replace("export async function checkRemoteAccess(native = Capacitor.isNativePlatform(), bridge = plugin) {",
        "export async function checkRemoteAccess() { return normalizeRemote(" + JSON.stringify(state.remote) + ");\n}\nasync function unused(native, bridge) {");
      return route.fulfill({ body, contentType: "text/javascript" });
    }
    if (!u.pathname.startsWith("/mobile/v1/")) return route.fulfill({ response: await route.fetch({ url: base + u.pathname }) });
    const p = u.pathname.slice(11), method = route.request().method();
    (state.calls ||= []).push({ path: p, method, body: method === "GET" ? null : route.request().postDataJSON() });
    let json = {}, status = 200;
    if (p === "compatibility") json = { api_major: 1, minimum_android_build: 0 };
    else if (p === "auth/login") json = { role: "client", subject: "capture", token: "capture-session" };
    else if (p === "session") json = { role: "client", subject: "00000000-0000-4000-8000-000000000001", mode: "synthetic-test" };
    else if (p === "account") json = { display_name: "Алия", card_last4: "1001", balance: "1240500", active_pause: state.pause === false ? null : ids[0], recipients: [{ name: "Арман", phone: "+77010000002" }, { name: "Дана", phone: "+77010000003" }] };
    else if (p === "wallet/operations") json = { items: operations };
    else if (p === "wallet/analytics") json = { outgoing: "162500", incoming: "85000", count: 3, series: [] };
    else if (p === "wallet/cash") json = null;
    else if (p === "inbox") json = { items: [] };
    else if (p === "requests") json = { request_id: ids[1] };
    else if (p.startsWith("wallet/mule-report/incoming")) json = { items: incoming };
    else if (p === "wallet/mule-report" && method === "POST") {
      const body = route.request().postDataJSON();
      json = { case_id: "eeeeeeee-eeee-4eee-8eee-eeeeeeeeeeee", report_id: ids[1], reported_at: new Date(now).toISOString(), reserved_kzt: "240000.00", available_kzt: "1000500.00", payments: body.original_ids.map((id) => ({ original_id: id, amount: "240000.00" })), code: "SB-7KQ4-M9DX", source: "self_reported" };
      state.mule = json;
    } else if (p === "wallet/mule-report" && method === "GET") json = state.mule ? { items: [state.mule] } : { items: [] };
    else if (p === "protection/pin" && method === "GET") json = { configured: !!state.pin };
    else if (p === "protection/pin" && method === "PUT") { state.pin = true; json = { configured: true }; }
    else if (p === "protection/pin/unlock") {
      const pin = route.request().postDataJSON().pin;
      if (pin === "0000") status = 403;
      else json = { unlocked: true, safe_check: pin === "4821" ? state.held || [] : [] };
    } else if (p === "protection/safe") json = { received: true };
    else if (p === "protection/rules" && method === "GET") json = state.rules ||= { max_new_recipient_kzt: null, night_transfers_off: false, relax_delay_hours: 24, pending: [] };
    else if (p === "protection/rules" && method === "POST") {
      const body = route.request().postDataJSON(), rules = state.rules ||= { max_new_recipient_kzt: null, night_transfers_off: false, relax_delay_hours: 24, pending: [] };
      const tomorrow = new Date(now + 24 * 3600 * 1000).toISOString();
      if ("max_new_recipient_kzt" in body) {
        const next = body.max_new_recipient_kzt, cur = rules.max_new_recipient_kzt;
        const stricter = next !== null && (cur === null || Number(next) < Number(cur));
        if (stricter) { rules.max_new_recipient_kzt = next + ".00"; rules.pending = rules.pending.filter((x) => x.field !== "max_new_recipient_kzt"); }
        else rules.pending = [...rules.pending.filter((x) => x.field !== "max_new_recipient_kzt"), { field: "max_new_recipient_kzt", value: next, effective_at: tomorrow }];
      }
      if ("night_transfers_off" in body) {
        if (body.night_transfers_off) { rules.night_transfers_off = true; rules.pending = rules.pending.filter((x) => x.field !== "night_transfers_off"); }
        else rules.pending = [...rules.pending.filter((x) => x.field !== "night_transfers_off"), { field: "night_transfers_off", value: false, effective_at: tomorrow }];
      }
      json = rules;
    } else if (p === "protection/credit-lock") {
      const lock = state.lock ||= { enabled: false, disable_at: null };
      if (method === "POST") {
        const action = route.request().postDataJSON().action;
        if (action === "enable") { lock.enabled = true; lock.disable_at = null; } else lock.disable_at = new Date(now + 24 * 3600 * 1000).toISOString();
      }
      json = lock;
    } else if (p === "protection/second-confirmation") {
      const second = state.second ||= { threshold_kzt: "200000", default_limit_kzt: "200000", wait_hours: 24, channel: "telegram", owner_channel_ready: true, contact_id: null, disable_at: null, contacts: [{ id: "aaaa1111-aaaa-4aaa-8aaa-aaaaaaaaaaaa", alias: "Айдар" }] };
      if (method === "POST") {
        const body = route.request().postDataJSON();
        if (body.action === "enable") { second.contact_id = body.contact_id; second.disable_at = null; if (body.limit_kzt) second.threshold_kzt = body.limit_kzt; }
        else second.disable_at = new Date(now + 24 * 3600 * 1000).toISOString();
      }
      json = second;
    } else if (p === "protection/family") json = { enabled: false, disable_at: null };
    else if (/^protection\/[^/]+\/check$/.test(p)) json = { transaction_id: ids[0], review_report_id: null, state: "none", server_time: new Date().toISOString(),
      second_confirmation: state.family ? { state: "pending", expires_at: new Date(Date.now() + (23 * 3600 + 59 * 60 + 12) * 1000).toISOString(), contact_alias: "Айдар", approved: false } : null };
    else if (p.startsWith("protection/")) json = { transaction_id: ids[0], review_report_id: null };
    else if (p === "api/payee-check") { const b = route.request().postDataJSON(); json = { recipient: b.recipient, bank: b.bank, status: "identified", display_name: "Арман Б.", source: "synthetic_directory", ask_about_call: false }; }
    else if (p === "api/transfers/evaluate") json = { ...operations[1], transaction_id: "ffffffff-ffff-4fff-8fff-ffffffffffff", status: "approved", amount: String(route.request().postDataJSON().amount), reasons: [], recipient: { display_name: "Арман Б." }, headline_ru: "Перевод выполнен", headline_kk: "Аударым орындалды" };
    else if (p.startsWith("api/transfers/")) json = { ...operations.find((r) => r.transaction_id === p.split("/").at(-1)), recipient: { display_name: "Арман Б." } };
    else if (/^wallet\/transfers\/[^/]+\/receipt$/.test(p)) json = receipt(p.split("/")[2]);
    else if (p.startsWith("wallet/participant-statements/")) status = 404;
    else if (p.endsWith("trusted-contacts")) json = { contacts: [] };
    else if (p.endsWith("/reports")) json = [];
    else if (p.endsWith("/scam-check")) {
      const body = route.request().postDataJSON();
      const ru = { language: "ru", status: "signals_detected", guidance: "Не переводите деньги и не называйте коды. Позвоните в банк по номеру 505.", signals: [{ code: "safe_account", explanation: "Просьба перевести на «безопасный счёт»" }, { code: "urgency", explanation: "Давление срочностью" }], limitation: "Проверка по учебным правилам." };
      const kk = { language: "kk", status: "signals_detected", guidance: "Ақша аудармаңыз, кодты айтпаңыз. Банкке 505 нөміріне хабарласыңыз.", signals: [{ code: "safe_account", explanation: "«Қауіпсіз шотқа» аудару өтініші" }, { code: "urgency", explanation: "Асықтыру" }], limitation: "Оқу ережелері бойынша тексеру." };
      json = body.language === "kk" ? { ...kk, alternate: ru } : { ...ru, alternate: kk };
    } else if (p.endsWith("/history") || p.endsWith("/information-requests")) json = [];
    await route.fulfill({ status, json });
  });
}

export async function signIn(page, lang) {
  await page.addInitScript((l) => localStorage.setItem("qadam.language", l), lang);
  await page.goto("https://wallet.test/");
  await page.locator("[data-action=password-login]").click();
  await page.locator("[name=login]").fill("client_demo");
  await page.locator("[name=password]").fill("capture");
  await page.locator("#personal-login [type=submit]").click();
  await page.locator("[data-nav=home]").waitFor();
  await page.waitForTimeout(400);
}

async function shot(page, file) {
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.waitForTimeout(250);
  // Grow the viewport to the page height so the fixed bottom navigation sits at the real bottom.
  const height = await page.evaluate(() => Math.max(844, document.documentElement.scrollHeight));
  await page.setViewportSize({ width: 390, height });
  await page.waitForTimeout(150);
  await page.screenshot({ path: file, animations: "disabled" });
  await page.setViewportSize({ width: 390, height: 844 });
  console.log("saved", path.relative(process.cwd(), file));
}

// Screens of the client safety suite: demo sign-in, family protection, my rules, duress PIN,
// the remote-control banner.
async function safetySuite(browser, lang) {
  const fresh = async (state) => {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
    await mock(page, state);
    return page;
  };
  let page = await fresh({});
  await page.addInitScript((l) => localStorage.setItem("qadam.language", l), lang);
  await page.goto("https://wallet.test/");
  await page.locator("[data-action=try-demo]").waitFor();
  await shot(page, path.join(out, `11-sign-in-demo-${lang}.png`));
  await page.close();

  const state = { ownRule: true, held: [ids[1]] };
  page = await fresh(state);
  await signIn(page, lang);
  await page.locator("[data-nav=settings]").click();
  await shot(page, path.join(out, `12-profile-safety-${lang}.png`));
  await page.locator("[data-action=family]").click();
  await page.locator(".family-limits").waitFor();
  await shot(page, path.join(out, `13-family-protection-${lang}.png`));
  await page.locator("[data-action=second-on]").click();
  await page.locator("[data-action=second-off]").waitFor();
  state.family = true;
  await page.locator("[data-nav=home]").click();
  await page.locator(`[data-detail="${ids[0]}"]`).first().click();
  await page.locator(".family-state").waitFor();
  await shot(page, path.join(out, `14-family-waiting-${lang}.png`));
  await page.locator("[data-nav=settings]").click();
  await page.locator("[data-action=rules]").click();
  await page.locator('[data-action=rule-limit][data-value="100000"]').click();
  await page.locator("[data-action=rule-night]").click();
  await page.locator("[data-action=credit-lock]").click();
  await page.locator('[data-action=rule-limit][data-value=""]').click();
  await page.locator(".rule-wait").first().waitFor();
  await shot(page, path.join(out, `15-my-rules-${lang}.png`));
  await page.locator("[data-nav=settings]").click();
  await page.locator("[data-action=pin-setup]").click();
  await page.locator("#pin-form").waitFor();
  await shot(page, path.join(out, `16-duress-pin-${lang}.png`));
  await page.locator("[name=pin]").fill("4821");
  await page.locator("[name=duress_pin]").fill("1357");
  await page.locator("#pin-form [type=submit]").click();
  await page.locator(".pin-on").waitFor();
  await page.locator("[data-nav=settings]").click();
  await page.locator("[data-action=logout]").click();
  await page.locator("[data-action=try-demo]").click();
  await page.locator("#unlock-form").waitFor();
  await shot(page, path.join(out, `17-pin-unlock-${lang}.png`));
  await page.locator("[name=unlock-pin]").fill("4821");
  await page.locator("#unlock-form [type=submit]").click();
  await page.locator("[data-nav=history]").click();
  await page.locator(".safe-now").waitFor();
  await shot(page, path.join(out, `18-im-safe-now-${lang}.png`));
  await page.close();

  page = await fresh({ remote: { apps: ["rustdesk"], screenCapture: false, captureKnown: true } });
  await signIn(page, lang);
  await page.locator(".transfer-primary").first().click();
  await page.locator(".remote-banner").waitFor();
  await shot(page, path.join(out, `19-remote-control-banner-${lang}.png`));
  await page.close();
}

if (import.meta.url === "file://" + process.argv[1]) {
  await mkdir(out, { recursive: true });
  const browser = await chromium.launch({ channel: process.env.PLAYWRIGHT_CHANNEL ?? "chrome" });
  for (const lang of langs) {
    const page = await browser.newPage({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2 });
    await mock(page);
    await signIn(page, lang);
    await shot(page, path.join(out, `01-home-${lang}.png`));
    await page.locator(".transfer-primary").first().click();
    await shot(page, path.join(out, `02-transfer-${lang}.png`));
    await page.locator("[data-nav=home]").click();
    await page.locator(`[data-detail="${ids[0]}"]`).first().click();
    await page.waitForTimeout(300);
    await shot(page, path.join(out, `03-pause-${lang}.png`));
    await page.locator("[data-nav=history]").click();
    await shot(page, path.join(out, `04-history-${lang}.png`));
    await page.locator("[data-nav=safety]").click();
    await shot(page, path.join(out, `05-safety-${lang}.png`));
    await page.locator("[data-nav=settings]").click();
    await shot(page, path.join(out, `06-profile-${lang}.png`));
    await page.locator("[data-nav=safety]").click();
    if (await page.locator('[data-action="mule"]').count()) {
      await page.locator('[data-action="mule"]').first().click();
      await page.locator("#mule-form").waitFor();
      for (let i = 0; i < 4; i++) await page.locator(".mule-question").nth(i).locator("input").nth(i === 3 ? 1 : 0).check();
      await shot(page, path.join(out, `07-mule-1-check-${lang}.png`));
      await page.locator("#mule-form [type=submit]").click();
      await page.locator(".mule-payment input").nth(1).check();
      await shot(page, path.join(out, `08-mule-2-freeze-${lang}.png`));
      await page.locator('[data-action="mule-freeze"]').click();
      await page.locator(".mule-receipt").waitFor();
      await shot(page, path.join(out, `09-mule-3-confirmation-${lang}.png`));
    }
    const shared = lang === "kk"
      ? "Сәлеметсіз бе, бұл банктің қауіпсіздік қызметі. Ақшаңызды тез арада қауіпсіз шотқа аударыңыз, кодты ешкімге айтпаңыз."
      : "Здравствуйте, это служба безопасности банка. Срочно переведите деньги на безопасный счёт и никому не говорите код.";
    await page.evaluate((text) => window.dispatchEvent(new CustomEvent("qadam-share", { detail: { kind: "text", text } })), shared);
    await page.locator(".verdict-title").waitFor();
    await shot(page, path.join(out, `10-share-check-${lang}.png`));
    await page.close();
    await safetySuite(browser, lang);
  }
  await browser.close();
}
