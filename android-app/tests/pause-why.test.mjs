import assert from "node:assert/strict";
import test from "node:test";
import { amountComparison, pauseReasons, pauseWhy } from "../www/pause-why.mjs";

const T = (ru, kk) => ru;
const E = v => String(v).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const tx = {
  risk_score: 74,
  reasons: [
    {code: "ACTIVE_CALL", score_delta: 25, reason_ru: "Идёт звонок", reason_kk: "Қоңырау", evidence: {}},
    {code: "AMOUNT_SPIKE", score_delta: 20, reason_ru: "Сумма выше обычной", reason_kk: "Сома жоғары",
      evidence: {ratio: "36,0", amount: "900 000", avg: "25 000"}},
    {code: "CUSTOMER_CANCELLED", score_delta: 0, reason_ru: "Клиент отменил", reason_kk: "Бас тартты", evidence: {}},
  ],
};

test("reasons come from the server response and skip the cancellation marker", () => {
  assert.deepEqual(pauseReasons(tx).map(r => r.code), ["ACTIVE_CALL", "AMOUNT_SPIKE"]);
  assert.deepEqual(pauseReasons({}), []);
});

test("comparison is built only from server evidence and is labelled synthetic", () => {
  assert.deepEqual(amountComparison(tx), {amount: "900 000", avg: "25 000", ratio: "36,0"});
  assert.equal(amountComparison({reasons: [tx.reasons[0]]}), null);
  const html = pauseWhy(tx, T, E, "ru");
  assert.match(html, /Почему пауза\?/);
  assert.match(html, /Синтетический учебный расчёт, не статистика реального банка/);
  assert.match(html, /74\/100/);
  assert.doesNotMatch(html, /Клиент отменил/);
});

test("nothing is rendered without reasons and server text is escaped", () => {
  assert.equal(pauseWhy({reasons: []}, T, E, "ru"), "");
  const evil = pauseWhy({reasons: [{code: "X", score_delta: 1, reason_ru: "<img onerror=1>"}]}, T, E, "ru");
  assert.doesNotMatch(evil, /<img/);
});

test("the explanation can be rendered open for a finished hold", () => {
  assert.match(pauseWhy(tx, T, E, "ru", true), /data-why-pause open>/);
  assert.doesNotMatch(pauseWhy(tx, T, E, "ru"), /data-why-pause open>/);
});
