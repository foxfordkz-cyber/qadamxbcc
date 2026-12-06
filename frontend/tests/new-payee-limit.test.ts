import assert from "node:assert/strict";
import { test } from "node:test";
import { transferSchema } from "../src/lib/contracts";
import { evaluateDemo } from "../src/lib/demo";
import { ids } from "../src/lib/demo-ids";

const start = Date.UTC(2026, 10, 20, 9);
const hour = 3_600_000;
const pay = (sender: string, recipient: string, amount: number) => transferSchema.parse({
  request_id: crypto.randomUUID(), sender_id: sender, recipient_id: recipient, amount: String(amount), context: {},
});

test("money to payees new today shares one 300 000 ₸ limit and the demo matches the API text", () => {
  assert.equal(evaluateDemo(pay(ids.sender, ids.stranger, 150_000), start - 2 * hour).status, "approved");
  const held = evaluateDemo(pay(ids.sender, ids.stranger, 160_000), start);
  assert.equal(held.status, "cooling_off");
  const limit = held.reasons.find(item => item.code === "NEW_PAYEE_DAILY_LIMIT");
  assert.equal(limit?.evidence?.total_kzt, 310_000);
  assert.equal(limit?.evidence?.payees, 1);
  assert.match(limit!.reason_kk, /310 000 ₸/);
  assert.match(limit!.reason_ru, /300 000 ₸ для новых получателей/);
});

test("a long-standing payee is outside the new-payee limit", () => {
  const rent = evaluateDemo(pay(ids.sender, ids.friend, 350_000), start + hour);
  assert.ok(rent.reasons.every(item => item.code !== "NEW_PAYEE_DAILY_LIMIT"));
});
