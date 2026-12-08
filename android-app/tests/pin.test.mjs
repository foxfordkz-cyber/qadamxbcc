import test from "node:test";
import assert from "node:assert/strict";
import { pinSetup, pinView } from "../www/pin.mjs";
import { deviceSignals, signalContext } from "../www/device-signals.mjs";

test("PIN pair is checked before it leaves the phone", () => {
  assert.deepEqual(pinSetup("4821", "4821", "1357"), {body: {pin: "4821", duress_pin: "1357"}});
  assert.equal(pinSetup("48", "48", "1357").error, "format");
  assert.equal(pinSetup("4821", "4822", "1357").error, "repeat");
  assert.equal(pinSetup("4821", "4821", "4821").error, "same");
});

test("the setup screen never prints a typed PIN", () => {
  const html = pinView({configured: true, saved: true}, {T: ru => ru, E: String});
  assert.equal(/value=/.test(html), false);
  assert.equal(html.match(/type="password"/g).length, 3);
});

test("only known positive device findings are sent", async () => {
  assert.deepEqual(signalContext({remote_access_apps: [], screen_share_active: false}), {});
  assert.deepEqual(signalContext({remote_access_apps: ["anydesk", "other"], screen_share_active: true}),
    {remote_access_apps: ["anydesk"], screen_share_active: true});
  assert.deepEqual(await deviceSignals(null), {});
  assert.deepEqual(await deviceSignals({read: async () => { throw Error("native"); }}), {});
});
