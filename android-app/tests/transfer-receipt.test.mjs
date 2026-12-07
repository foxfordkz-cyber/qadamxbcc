import assert from "node:assert/strict";
import test from "node:test";
import { checkUrl, fullTime, groupCode, hasReceipt, receiptView } from "../www/transfer-receipt.mjs";
import { qrSvg } from "../www/qr.mjs";

const E = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const button = (action, label) => `<button data-action="${action}">${E(label)}</button>`;
const amount = (v) => Number(v).toLocaleString("ru-RU").replace(/\s/g, " ") + " ₸";
const helpers = (lang) => ({ T: (ru, kk) => (lang === "ru" ? ru : kk), E, amount, button, lang, origin: "https://wallet.test" });
const data = {
  receipt: {
    v: 1, issuer: "saq-bol", code: "AbCdEfGhIjKlMnOpQrStUv", operation: "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
    amount: "150000.00", currency: "KZT", decision: "hold", decided_at: "2026-12-06T09:05:00+00:00",
    reasons: ["NEW_RECIPIENT", "ACTIVE_CALL"], outcome: "cancelled", actor: "client",
    resolution_code: "CUSTOMER_CANCELLED", resolved_at: "2026-12-06T09:09:00+00:00",
    record: "7f3a91c20b4e" + "0".repeat(52), key: "0123456789abcdef",
  },
  signature: "ab".repeat(64), public_key: "cd".repeat(32),
  record_short: "7F3A91C20B4E", check_path: "/r/AbCdEfGhIjKlMnOpQrStUv.7f3a91c20b4e",
  recipient: { display_name: "Арман Б.", iban_masked: "KZ** •••• 0002" },
  reasons: [
    { code: "NEW_RECIPIENT", reason_ru: "Новый получатель", reason_kk: "Жаңа алушы" },
    { code: "ACTIVE_CALL", reason_ru: "Перевод во время звонка <script>", reason_kk: "Қоңырау кезіндегі аударым" },
  ],
  resolution: { code: "CUSTOMER_CANCELLED", reason_ru: "Клиент отменил перевод. Средства не отправлены.", reason_kk: "Клиент аударымды тоқтатты. Қаражат жіберілген жоқ." },
};
const url = "https://wallet.test/r/AbCdEfGhIjKlMnOpQrStUv.7f3a91c20b4e";

test("Russian receipt shows the decision, outcome, actor, reasons, record code and QR", () => {
  const html = receiptView(data, helpers("ru"));
  for (const text of ["Квитанция", "Решение банка по переводу", "Пауза для проверки", "Отменён, деньги на счёте",
    "Кто действовал", ">Вы<", "Новый получатель", "Клиент отменил перевод", "Проверка подлинности",
    "7F3A 91C2 0B4E", "06.12.2026 · 14:05", "06.12.2026 · 14:09", "Арман Б. · KZ** •••• 0002",
    "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", "Открыть страницу проверки", 'data-action="refresh-detail"']) {
    assert.ok(html.includes(text), text);
  }
  assert.ok(html.includes(qrSvg(url, "QR-код проверки квитанции")));
  assert.ok(html.includes(`href="${url}"`));
  assert.ok(html.includes("&#60;script&#62;"));
  assert.ok(!html.includes("<script>"));
  assert.ok(!/Түбіртек|Сіз/.test(html));
});

test("Kazakh receipt uses the Kazakh copy and reasons", () => {
  const html = receiptView({ ...data, receipt: { ...data.receipt, outcome: "released", actor: "client" } }, helpers("kk"));
  for (const text of ["Түбіртек", "Аударым бойынша банк шешімі", "Тексеруге арналған кідіріс", "Кідірістен кейін жіберілді",
    "Кім әрекет етті", ">Сіз<", "Жаңа алушы", "Қоңырау кезіндегі аударым", "Түпнұсқалығын тексеру", "Жазба коды",
    "Тексеру бетін ашу", "Түбіртекті тексеру QR-коды"]) {
    assert.ok(html.includes(text), text);
  }
  assert.ok(!/Квитанция|Причины решения|Новый получатель/.test(html));
});

test("held and blocked receipts, unavailable and unverifiable states", () => {
  const blocked = receiptView({ ...data, resolution: null, receipt: { ...data.receipt, decision: "block", outcome: "blocked", actor: "bank", resolved_at: null, resolution_code: null } }, helpers("ru"));
  assert.ok(blocked.includes("Перевод остановлен"));
  assert.ok(blocked.includes("Банк, автоматическая проверка"));
  assert.ok(!blocked.includes("Завершено"));
  assert.match(receiptView({ unavailable: true }, helpers("ru")), /квитанция не формируется/);
  assert.match(receiptView({ unavailable: true }, helpers("kk")), /түбіртек жасалмайды/);
  const broken = receiptView({ unverifiable: true }, helpers("kk"));
  assert.match(broken, /505/);
  assert.ok(!broken.includes("<svg"));
});

test("only paused, stopped or released-after-pause transfers offer a receipt", () => {
  assert.equal(hasReceipt({ status: "cooling_off" }), true);
  assert.equal(hasReceipt({ status: "cancelled" }), true);
  assert.equal(hasReceipt({ status: "blocked" }), true);
  assert.equal(hasReceipt({ status: "approved", resolved_at: "2026-12-06T09:09:00Z" }), true);
  assert.equal(hasReceipt({ status: "approved", resolved_at: null }), false);
  assert.equal(hasReceipt(null), false);
});

test("the QR link is built only from a well-formed check path on the wallet's own origin", () => {
  assert.equal(checkUrl("https://wallet.test/", data), url);
  for (const check_path of ["//evil.test/r/AbCdEfGhIjKlMnOpQrStUv.7f3a91c20b4e", "javascript:alert(1)", "/r/short.7f3a91c20b4e", ""]) {
    assert.equal(checkUrl("https://wallet.test", { check_path }), "");
  }
  assert.equal(groupCode("7F3A91C20B4E"), "7F3A 91C2 0B4E");
  assert.equal(fullTime("not a date"), "—");
});
