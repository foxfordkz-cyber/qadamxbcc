import assert from "node:assert/strict";
import test from "node:test";
import { entryUrl, isJuryStand, walletEntry } from "../src/lib/wallet-warmup";

test("one-tap jury entries open the jury stand's signed demo route in the visitor's language", () => {
  const officer = new URL(entryUrl("jury-officer", "ru")!);
  assert.match(officer.pathname, /\/jury\/demo\/officer$/);
  assert.equal(officer.searchParams.get("lang"), "ru");
  const client = new URL(entryUrl("jury-client", "kk")!);
  assert.match(client.pathname, /\/jury\/demo\/client$/);
  assert.equal(client.searchParams.get("lang"), "kk");
});

test("one-tap entries go through the warm-up page and use the jury readiness probe", () => {
  assert.equal(walletEntry("jury-officer", false), "/connect?stand=jury-officer");
  assert.ok(isJuryStand("jury-client") && isJuryStand("jury") && !isJuryStand("wallet"));
  assert.equal(entryUrl("wallet", "ru"), entryUrl("wallet", "kk"));
  assert.equal(entryUrl("nope", "kk"), null);
});
