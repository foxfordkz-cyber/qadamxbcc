import assert from "node:assert/strict";
import test from "node:test";
import { changes, parseLimit, rulesView } from "../www/rules.mjs";

const rules = { max_new_recipient_kzt: "50000.00", night_transfers_off: false, relax_delay_hours: 24, pending: [] };
const ui = { T: (ru) => ru, E: String, amount: (v) => v + " ₸", when: String, button: (a, l) => `<button data-action="${a}">${l}</button>` };

test("a limit is a positive amount, empty removes it", () => {
  assert.equal(parseLimit(" 50 000,50 "), "50000.50");
  assert.equal(parseLimit(""), null);
  for (const bad of ["0", "-5", "abc", "1.234"]) assert.equal(parseLimit(bad), undefined);
});

test("only changed rules are sent", () => {
  assert.deepEqual(changes(rules, "50000", false), {});
  assert.deepEqual(changes(rules, "", true), { max_new_recipient_kzt: null, night_transfers_off: true });
  assert.equal(changes(rules, "x", true), undefined);
});

test("a lock that is waiting to switch off can be kept on", () => {
  const view = (lock) => rulesView({ rules, lock }, ui);
  assert.match(view({ enabled: false, disable_at: null }), /credit-lock-on/);
  assert.match(view({ enabled: true, disable_at: null }), /credit-lock-off/);
  assert.match(view({ enabled: true, disable_at: "2026-12-09" }), /credit-lock-on/);
});
