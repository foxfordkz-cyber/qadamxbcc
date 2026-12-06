import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { foldMessage, messageMatches, messageSignals, type MessageSignal } from "../src/lib/message-patterns.mjs";

type Vector = { input: string; folded: string };
// The server engine (backend/tests/test_scam_check.py) is pinned to the same vectors.
const { vectors } = JSON.parse(
  readFileSync(new URL("../../backend/qa/scam_obfuscation_v1.json", import.meta.url), "utf8"),
) as { vectors: Vector[] };

// The highlighted phrase must be the exact substring the client typed, not the folded copy.
function expectMatch(text: string, code: MessageSignal, phrase: string) {
  const match = messageMatches(text).find(item => item.code === code);
  assert.ok(match, `${code} missing for ${text}`);
  assert.equal(match.phrase, phrase);
  assert.ok(text.includes(match.phrase));
}

test("the on-device check folds every shared vector exactly like the server", () => {
  assert.ok(vectors.length >= 30);
  for (const { input, folded } of vectors) assert.equal(foldMessage(input), folded, input);
});

test("disguised Russian requests are caught and highlighted as typed", () => {
  expectMatch("Сообщите к0д из смс", "codeRequest", "Сообщите к0д");
  expectMatch("Назовите п а р о л ь", "codeRequest", "Назовите п а р о л ь");
  expectMatch("Срочно. Назовите п@роль!", "codeRequest", "Назовите п@роль");
  expectMatch("Переведите деньги на б-е-з-о-п-а-с-н-ы-й счёт", "safeAccount", "Переведите деньги на б-е-з-о-п-а-с-н-ы-й счёт");
  expectMatch("Срочно! Переведите деньги на б_е_з_о_п_а_с_н_ы_й счёт.", "safeAccount", "Переведите деньги на б_е_з_о_п_а_с_н_ы_й счёт");
  expectMatch("Пεреведите деньги на безοпасный счёт", "safeAccount", "Пεреведите деньги на безοпасный счёт");
  expectMatch("Пере\u0301ведите де\u0301ньги на безопа\u0301сный счёт", "safeAccount", "Пере\u0301ведите де\u0301ньги на безопа\u0301сный счёт");
  expectMatch("Назовите пароооль сейчас", "codeRequest", "Назовите пароооль");
  expectMatch("Сооообщите код", "codeRequest", "Сооообщите код");
  expectMatch("HАЗОВИТЕ ПАРОЛЬ", "codeRequest", "HАЗОВИТЕ ПАРОЛЬ");
  expectMatch("ПЕРЕBЕДИТЕ ДЕНЬГИ НА БЕЗОПАСНЫЙ СЧЁТ", "safeAccount", "ПЕРЕBЕДИТЕ ДЕНЬГИ НА БЕЗОПАСНЫЙ СЧЁТ");
  expectMatch("Мы из 6анка", "bankClaim", "Мы из 6анка");
  expectMatch("Держите в т а й н е", "secrecy", "Держите в т а й н е");
  expectMatch("Бе\u200bзопасность: н и к о м у не говорите", "secrecy", "н и к о м у не говори");
});

test("disguised Kazakh requests are caught and highlighted as typed", () => {
  expectMatch("Aқшaны қayіпсіз шoтқa ayдapыңыз", "safeAccount", "қayіпсіз шoтқa ayдapыңыз");
  expectMatch("Ақшαны қαуіпсіз шοтқа аударыңыз", "safeAccount", "қαуіпсіз шοтқа аударыңыз");
  expectMatch("Ақшаны қауiпсiз шотқа аударыңыз", "safeAccount", "қауiпсiз шотқа аударыңыз");
  expectMatch("Ақшаны қ а у і п с і з шотқа аударыңыз", "safeAccount", "қ а у і п с і з шотқа аударыңыз");
  expectMatch("Ақшаны қа\u0301уіпсіз шотқа ауда\u0301рыңыз", "safeAccount", "қа\u0301уіпсіз шотқа ауда\u0301рыңыз");
  expectMatch("Ақшаны қауііііпсіз шотқа аударыңыз", "safeAccount", "қауііііпсіз шотқа аударыңыз");
  expectMatch("Растау к0дын айтыңыз", "codeRequest", "к0дын айтыңыз");
  expectMatch("Құпиясөзді ж і б е р і ң і з", "codeRequest", "Құпиясөзді ж і б е р і ң і з");
  expectMatch("Мен БAHK ҚЫЗМЕТКЕРІМІН", "bankClaim", "БAHK ҚЫЗМЕТКЕРІМІН");
});

test("ordinary text, amounts, contacts and warnings gain no signals", () => {
  for (const text of [
    "Перевёл 1000 тг маме за 10мин",
    "А я в банк схожу, и с мамой поговорю",
    "Мен ертең банкке барамын, а сен үйде бол",
    "Никому не сообщайте код",
    "Никогда не сообщите к0д",
    "Қауіпсіз шотқа ақша аудармаңыз",
    "Позвоните +7 (700) 000-00-00, счёт KZ000000000000000000, карта 4400 4302 1234 5678",
    "Пишите на иван@почта.рф",
  ]) assert.deepEqual(messageSignals(text), [], text);
  assert.equal(foldMessage("Перевёл 1000 тг маме за 10мин"), "перевел 1000 тг маме за 10мин");
});
