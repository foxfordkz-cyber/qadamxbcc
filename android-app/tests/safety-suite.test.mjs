import test from "node:test";
import assert from "node:assert/strict";
import { effectiveText, ownRuleFirst, ownRuleText, rulesView } from "../www/rules.mjs";
import { pinProblem, pinSetupView, safeView, transferPinField, unlockView } from "../www/duress.mjs";
import { pauseReasons } from "../www/pause-why.mjs";

const ru = (r) => r, kk = (_, k) => k;
const E = (v) => String(v ?? "").replace(/[&<>"]/g, (c) => "&#" + c.charCodeAt(0) + ";");
const amount = (v) => Number(v).toLocaleString("ru-RU").replace(/ /g, " ") + " ₸";
const button = (a, l, c = "") => `<button data-action="${a}" class="${c}">${l}</button>`;

test("relaxing a rule says exactly when it takes effect, tightening shows nothing to wait for", () => {
  const now = new Date(2026, 11, 8, 14, 32);
  const tomorrow = new Date(2026, 11, 9, 14, 32).toISOString();
  assert.equal(effectiveText(tomorrow, ru, now), "вступит в силу завтра в 14:32");
  assert.equal(effectiveText(tomorrow, kk, now), "ертең 14:32 күшіне енеді");
  const html = rulesView({ max_new_recipient_kzt: "100000.00", night_transfers_off: true, pending: [{ field: "max_new_recipient_kzt", value: null, effective_at: tomorrow }] },
    { enabled: true, disable_at: null }, { T: ru, E, amount });
  assert.match(html, /data-value="100000" aria-pressed="true"/);
  assert.match(html, /data-action="rule-night" role="switch" aria-checked="true"/);
  assert.match(html, /data-action="credit-lock" role="switch" aria-checked="true"/);
  assert.match(html, /Ослабление вступит в силу/);
  assert.match(html, /через 24 часа/);
  const kkHtml = rulesView({ max_new_recipient_kzt: null, night_transfers_off: false, pending: [] }, { enabled: false }, { T: kk, E, amount });
  assert.match(kkHtml, /Менің ережелерім/);
  assert.match(kkHtml, /data-value="" aria-pressed="true"/);
  assert.doesNotMatch(kkHtml, /rule-wait/);
});

test("the pause screen names the client's own rule first", () => {
  const tx = { reasons: [
    { code: "NEW_RECIPIENT", reason_ru: "Новый получатель", reason_kk: "Жаңа алушы" },
    { code: "CLIENT_RULE_BREACH", reason_ru: "Этот перевод нарушает правило, которое вы задали сами.", reason_kk: "Бұл аударым сіз белгілеген ережені бұзады.", evidence: { rules: "max_new_recipient,night_off", limit: "100 000 ₸" } },
  ] };
  const reasons = pauseReasons(tx);
  assert.equal(reasons[0].code, "CLIENT_RULE_BREACH");
  assert.match(reasons[0].reason_ru, /^Ваше правило: новому получателю — не больше 100 000 ₸; без переводов ночью/);
  assert.match(reasons[0].reason_kk, /^Сіздің ережеңіз: жаңа алушыға — ең көбі 100 000 ₸/);
  assert.equal(ownRuleText({ evidence: {} }, ru), "");
  assert.deepEqual(ownRuleFirst([{ code: "A" }, { code: "CLIENT_RULE_BREACH" }]).map((r) => r.code), ["CLIENT_RULE_BREACH", "A"]);
});

test("duress PIN setup explains itself and never prefills a PIN", () => {
  assert.equal(pinProblem("4821", "4821"), "same");
  assert.equal(pinProblem("48", "1357"), "format");
  assert.equal(pinProblem("4821", "1357"), "");
  const html = pinSetupView({ configured: false }, { T: ru, E, button });
  assert.match(html, /Если вас заставляют сделать перевод, введите этот PIN: приложение будет выглядеть как обычно, банк задержит деньги и позвонит вам\./);
  assert.doesNotMatch(html, /value=/);
  assert.match(pinSetupView({ configured: true }, { T: kk, E, button }), /Мәжбүрлеу PIN-коды/);
  assert.match(transferPinField(ru), /type="password"[^>]*inputmode="numeric"[^>]*autocomplete="off"/);
  assert.match(unlockView({ T: ru, button }), /id="unlock-form"/);
});

test("'I'm safe now' appears only for the transfers the normal PIN unlocked", () => {
  assert.equal(safeView([], [], { T: ru, E, amount, when: String }), "");
  const html = safeView(["t1"], [{ transaction_id: "t1", counterparty: "Арман", amount: "150000", created_at: "08.12" }], { T: ru, E, amount, when: String });
  assert.match(html, /data-safe="t1"/);
  assert.match(html, /Я в безопасности/);
  assert.match(html, /Арман/);
});
