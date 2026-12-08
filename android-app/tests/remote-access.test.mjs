import test from "node:test";
import assert from "node:assert/strict";
import { checkRemoteAccess, normalizeRemote, remoteBanner, remoteContext } from "../www/remote-access.mjs";

const ru = (r) => r, kk = (_, k) => k, E = String;

test("the plugin bridge passes only codes the server accepts", async () => {
  const bridge = { check: async () => ({ apps: ["rustdesk", "rustdesk", "evil", "anydesk"], screenCapture: true, captureKnown: true }) };
  assert.deepEqual(await checkRemoteAccess(true, bridge), { apps: ["rustdesk", "anydesk"], screenCapture: true, captureKnown: true });
  const broken = { check: async () => { throw new Error("not implemented"); } };
  assert.deepEqual(await checkRemoteAccess(true, broken), { apps: [], screenCapture: false, captureKnown: false });
  assert.deepEqual(await checkRemoteAccess(false, bridge), { apps: [], screenCapture: false, captureKnown: false });
  assert.deepEqual(remoteContext({ apps: ["anydesk"], screenCapture: "yes" }), { remote_access_apps: ["anydesk"], screen_share_active: false });
});

test("the banner is calm, names the app and appears only when something is found", () => {
  assert.equal(remoteBanner(normalizeRemote(null), ru, E), "");
  const html = remoteBanner({ apps: ["rustdesk"] }, ru, E);
  assert.match(html, /Найдено приложение для удалённого управления \(RustDesk\)\./);
  assert.match(html, /Банк никогда не просит его устанавливать\. Закройте его, прежде чем продолжить\./);
  assert.match(remoteBanner({ apps: ["anydesk"] }, kk, E), /Банк оны орнатуды ешқашан сұрамайды/);
  assert.match(remoteBanner({ apps: [], screenCapture: true }, ru, E), /показывают или записывают/);
});
