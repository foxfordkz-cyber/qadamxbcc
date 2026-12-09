import assert from "node:assert/strict";
import test from "node:test";
import { PROBE_MS, caption, command, focus, juryApi, juryProbe, LiveDemo, STEPS, TOTAL, type Api, type View } from "../src/lib/demo-live";

/** A stand double that answers like jury_autopilot.py: create, next?step=, reset. */
function stand(options: { failAt?: number; hangAt?: number; down?: boolean } = {}) {
  let done = 0;
  let generation = 0;
  const calls: string[] = [];
  const snapshot = () => ({
    room: "room-key", run: generation + 1, step: done, total: TOTAL, done: done === TOTAL,
    steps: STEPS.map((item, index) => ({
      step: index + 1, key: item.key, screen: item.screen,
      title_kk: item.title[0], title_ru: item.title[1], caption_kk: item.caption[0], caption_ru: item.caption[1],
      status: index < done ? "done" : "pending",
      ...(index < done ? { latency_ms: 12.5, result: { step: index + 1 } } : {}),
    })),
  });
  const api: Api = async path => {
    calls.push(path);
    await Promise.resolve();
    if (options.down) throw new Error("TimeoutError");
    if (path === "") return { status: 201, body: snapshot() };
    if (path.endsWith("/reset")) { done = 0; generation++; return { status: 200, body: snapshot() }; }
    const step = Number(new URL(path, "http://x").searchParams.get("step"));
    if (step === options.hangAt) throw new Error("TimeoutError");
    if (step === options.failAt) { options.failAt = undefined; return { status: 409, body: { detail: "autopilot_step_failed" } }; }
    if (step === done + 1) done++;
    return { status: 200, body: snapshot() };
  };
  const probe = async () => !options.down;
  return { api, probe, calls, get done() { return done; } };
}

const settle = () => new Promise(resolve => setTimeout(resolve, 0));

test("keys map to the presenter's commands", () => {
  for (const key of [" ", "ArrowRight", "PageDown", "Enter"]) assert.equal(command(key), "next");
  for (const key of ["r", "R", "к"]) assert.equal(command(key), "reset");
  assert.equal(command("l"), "lang");
  assert.equal(command("f"), "fullscreen");
  assert.equal(command("o"), "offline");
  for (const key of ["ArrowLeft", "x", "Tab", "Escape"]) assert.equal(command(key), null);
});

test("eight presses run the whole chain on the stand, one step each, in order", async () => {
  const fake = stand();
  const views: View[] = [];
  const demo = new LiveDemo(fake.api, fake.probe, view => views.push(view));
  await demo.start();
  assert.equal(demo.view.mode, "live");
  assert.equal(demo.view.step, 0);
  assert.equal(caption(demo.view, "kk"), null);
  for (let press = 1; press <= TOTAL; press++) {
    await demo.press(" ");
    assert.equal(demo.view.step, press);
    assert.deepEqual(caption(demo.view, "kk"), { title: STEPS[press - 1].title[0], text: STEPS[press - 1].caption[0] });
    assert.deepEqual(caption(demo.view, "ru"), { title: STEPS[press - 1].title[1], text: STEPS[press - 1].caption[1] });
  }
  assert.deepEqual(fake.calls, ["", ...Array.from({ length: TOTAL }, (_, i) => `/room-key/next?step=${i + 1}`)]);
  // A ninth press does nothing: the run is finished.
  await demo.press("ArrowRight");
  assert.equal(demo.view.step, TOTAL);
  assert.equal(fake.calls.length, TOTAL + 1);
  assert.equal(demo.view.mode, "live");
});

test("presses made while a step is running are queued, not lost or doubled", async () => {
  const fake = stand();
  const demo = new LiveDemo(fake.api, fake.probe);
  await demo.start();
  await Promise.all([demo.press(" "), demo.press(" "), demo.press(" ")]);
  await settle();
  assert.equal(demo.view.step, 3);
  assert.equal(fake.done, 3);
  assert.deepEqual(fake.calls.slice(1), ["/room-key/next?step=1", "/room-key/next?step=2", "/room-key/next?step=3"]);
});

test("R resets the room on the stand and starts again from step 0", async () => {
  const fake = stand();
  const demo = new LiveDemo(fake.api, fake.probe);
  await demo.start();
  for (let i = 0; i < 5; i++) await demo.press(" ");
  await demo.press("r");
  assert.equal(demo.view.step, 0);
  assert.equal(demo.view.target, 0);
  assert.equal(fake.calls.at(-1), "/room-key/reset");
  await demo.press(" ");
  assert.equal(demo.view.step, 1);
});

test("a failed step stays on the stand and asks for another press", async () => {
  const fake = stand({ failAt: 2 });
  const demo = new LiveDemo(fake.api, fake.probe);
  await demo.start();
  await demo.press(" ");
  await demo.press(" ");
  assert.equal(demo.view.mode, "live");
  assert.equal(demo.view.step, 1);
  assert.equal(demo.view.notice, "retry");
  await demo.press(" ");
  assert.equal(demo.view.step, 2);
  assert.equal(demo.view.notice, null);
});

test("no answer from the stand switches to the video; keys keep stepping the captions", async () => {
  const demo = new LiveDemo(stand({ down: true }).api, async () => false);
  await demo.start();
  assert.equal(demo.view.mode, "offline");
  for (let i = 0; i < TOTAL + 2; i++) await demo.press(" ");
  assert.equal(demo.view.step, TOTAL);
  assert.equal(caption(demo.view, "kk")?.title, STEPS[TOTAL - 1].title[0]);
  await demo.press("r");
  // R tries the stand again; it is still down, so the page is back on the video at step 0.
  assert.equal(demo.view.mode, "offline");
  assert.equal(demo.view.step, 0);
});

test("a timeout in the middle of the run keeps the step and continues offline", async () => {
  const demo = new LiveDemo(stand({ hangAt: 4 }).api, async () => true);
  await demo.start();
  for (let i = 0; i < 3; i++) await demo.press(" ");
  await demo.press(" ");
  assert.equal(demo.view.mode, "offline");
  assert.equal(demo.view.step, 3);
  await demo.press(" ");
  assert.equal(demo.view.step, 4);
});

test("an unusable answer counts as offline", async () => {
  const demo = new LiveDemo(async () => ({ status: 200, body: { room: "x" } }), async () => true);
  await demo.start();
  assert.equal(demo.view.mode, "offline");
});

test("a stand that does not answer the probe in time counts as down; steps also time out", async () => {
  const server = await import("node:http").then(http => http.createServer(() => undefined));
  await new Promise<void>(resolve => server.listen(0, "127.0.0.1", resolve));
  const { port } = server.address() as { port: number };
  const started = Date.now();
  assert.equal(await juryProbe(`http://127.0.0.1:${port}`, 200)(), false);
  await assert.rejects(juryApi(`http://127.0.0.1:${port}`, { setup: 200, step: 200 })("/room/next?step=1"));
  assert.ok(Date.now() - started < 2_000);
  assert.equal(PROBE_MS, 3_000);
  server.closeAllConnections();
  server.close();
});

test("the highlighted pane follows the step's screen", () => {
  assert.deepEqual(Array.from({ length: TOTAL }, (_, i) => focus(i + 1)), ["client", "client", "client", "guardian", "guardian", "officer", "officer", "client"]);
});
