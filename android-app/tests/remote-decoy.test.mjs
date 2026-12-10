import test from "node:test";
import assert from "node:assert/strict";
import { live, revealDecoys, revealView, watchRemoteSession } from "../www/remote-decoy.mjs";

const flush = () => new Promise(r => setTimeout(r, 0));
const manualTimers = () => {
  const fns = [];
  return {fns, setInterval: fn => fns.push(fn), clearInterval: () => fns.splice(0)};
};

test("live only for an active remote session", () => {
  assert.equal(live({screen_share_active: true}), true);
  assert.equal(live({remote_access_apps: ["rustdesk"]}), false);
  assert.equal(live({}), false);
});

test("the truth is asked for once per ended session, never during one", async () => {
  const states = [true, true, false, false, true, false];
  let calls = 0;
  const timers = manualTimers();
  const stop = watchRemoteSession(async () => { calls++; }, {
    read: async () => ({screen_share_active: states.shift()}), listen: null, timers,
  });
  await flush();
  assert.equal(calls, 0, "session active at start");
  for (let i = 0; i < 5; i++) { timers.fns[0](); await flush(); }
  assert.equal(calls, 2, "two sessions ended");
  stop();
  assert.equal(timers.fns.length, 0);
});

test("a pending truth is delivered at start when nobody is connected", async () => {
  let calls = 0;
  const stop = watchRemoteSession(async () => { calls++; }, {
    read: async () => ({}), listen: null, timers: manualTimers(),
  });
  await flush();
  assert.equal(calls, 1);
  stop();
});

test("native change events end the session without waiting for the poll", async () => {
  let fire, calls = 0, removed = false;
  const stop = watchRemoteSession(async () => { calls++; }, {
    read: async () => ({screen_share_active: true}),
    listen: cb => { fire = cb; return {remove: () => { removed = true; }}; },
    timers: manualTimers(),
  });
  await flush();
  fire({screen_share_active: false});
  await flush();
  assert.equal(calls, 1);
  stop();
  await flush();
  assert.equal(removed, true);
});

test("reveal returns null when there is nothing to tell", async () => {
  const gw = body => ({request: async (path, method) => {
    assert.equal(path, "/protection/remote-session/ended");
    assert.equal(method, "POST");
    return body;
  }});
  assert.equal(await revealDecoys(gw({revealed: [], message_kk: null, message_ru: null})), null);
  const got = await revealDecoys(gw({revealed: [{amount: "120000.00"}], message_ru: "x", message_kk: "y"}));
  assert.equal(got.revealed.length, 1);
});

test("the explanation is calm and bilingual", () => {
  const result = {revealed: [{transaction_id: "t", amount: "120000.00"}],
    message_ru: "Кто-то управлял вашим телефоном. Деньги с вашего счёта не ушли.",
    message_kk: "Телефоныңызды басқа біреу басқарып тұрды. Шотыңыздан ақша шыққан жоқ."};
  const E = v => String(v).replace(/</g, "&lt;");
  const ru = revealView(result, {T: (r) => r, E, lang: "ru"});
  assert.match(ru, /Деньги с вашего счёта не ушли/);
  assert.match(ru, /Ваши деньги на месте/);
  assert.match(ru, /120[\s ]000 ₸/);
  assert.match(ru, /data-action="decoy-ok"/);
  const kk = revealView(result, {T: (r, k) => k, E, lang: "kk"});
  assert.match(kk, /ақша шыққан жоқ/);
  assert.match(kk, /Ақшаңыз орнында/);
  assert.equal(revealView(null, {T: r => r, E, lang: "ru"}), "");
});
