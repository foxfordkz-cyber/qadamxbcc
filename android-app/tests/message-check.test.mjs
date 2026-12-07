import assert from "node:assert/strict";
import test from "node:test";
// npm test vendors the shared on-device rules first; this is the exact copy the wallet loads.
import { messageMatches } from "../www/vendor/message-patterns.mjs";

test("the wallet check catches disguised RU/KK requests and highlights what the client typed", () => {
  assert.deepEqual(messageMatches("Сообщите к0д из смс"), [{code: "codeRequest", phrase: "Сообщите к0д"}]);
  assert.deepEqual(messageMatches("Назовите п а р о л ь"), [{code: "codeRequest", phrase: "Назовите п а р о л ь"}]);
  assert.deepEqual(messageMatches("Aқшaны қayіпсіз шoтқa ayдapыңыз"), [{code: "safeAccount", phrase: "қayіпсіз шoтқa ayдapыңыз"}]);
  assert.deepEqual(messageMatches("Перевёл 1000 тг маме за 10мин"), []);
  assert.deepEqual(messageMatches("Никому не сообщайте код"), []);
});
