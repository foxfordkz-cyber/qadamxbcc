import assert from "node:assert/strict";
import test from "node:test";
import { shouldAutoStartFeed } from "../src/lib/soc-dashboard-session";

const base = { readOnly: false, mode: "transfers" as const, canStart: true, active: false, inFlight: false, ledgerTotal: 0, alreadyStarted: false };

test("an empty SOC starts the synthetic feed on first open", () => {
  assert.equal(shouldAutoStartFeed(base), true);
});

test("the auto start never overrides history, an officer's stop, or a stand without a feed", () => {
  assert.equal(shouldAutoStartFeed({ ...base, ledgerTotal: 12 }), false);
  assert.equal(shouldAutoStartFeed({ ...base, ledgerTotal: undefined }), false);
  assert.equal(shouldAutoStartFeed({ ...base, alreadyStarted: true }), false);
  assert.equal(shouldAutoStartFeed({ ...base, canStart: false }), false);
  assert.equal(shouldAutoStartFeed({ ...base, readOnly: true }), false);
  assert.equal(shouldAutoStartFeed({ ...base, mode: "cases" }), false);
  assert.equal(shouldAutoStartFeed({ ...base, active: true }), false);
  assert.equal(shouldAutoStartFeed({ ...base, inFlight: true }), false);
});
