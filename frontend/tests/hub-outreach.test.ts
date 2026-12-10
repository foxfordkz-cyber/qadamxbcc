import assert from "node:assert/strict";
import test from "node:test";
import { ApiError, validateApiResponse } from "../src/lib/contracts";
import { recipientFlagDemo, setRecipientFlagDemo } from "../src/lib/demo";
import { ids } from "../src/lib/demo-ids";
import type { OutreachPreview, OutreachRun, OutreachTask } from "../src/lib/hub-outreach";
import { staticApi } from "../src/lib/static-api";

const call = <T>(path: string, init?: RequestInit) => staticApi(path, init) as Promise<T>;

test("hub outreach: preview, confirm, then the callback queue records each call", async () => {
  const hub = ids.hub;
  await assert.rejects(call(`soc/hubs/${hub}/outreach/preview`), (error: unknown) => error instanceof ApiError && error.code === "hub_not_flagged");
  setRecipientFlagDemo(hub, { flagged: true, note: "Synthetic test hub", expected_version: recipientFlagDemo(hub).version, request_id: crypto.randomUUID() });

  const preview = await call<OutreachPreview>(`soc/hubs/${hub}/outreach/preview`);
  assert.equal(preview.found, preview.items.length);
  assert.ok(preview.items.some(row => row.via === "drop" && row.drop));
  assert.ok(preview.items.every(row => /^\S+ \S\.$/.test(row.client)), "names are masked to a first name and an initial");
  const scores = preview.items.map(row => row.priority);
  assert.deepEqual(scores, [...scores].sort((a, b) => b - a));
  // The preview creates nothing.
  assert.equal((await call<{ items: OutreachTask[] }>(`soc/outreach/tasks?hub_id=${hub}`)).items.length, 0);

  const run = await call<OutreachRun>(`soc/hubs/${hub}/outreach`, { method: "POST", body: "{}" });
  assert.equal(run.created, preview.found);
  assert.equal(run.telegram_queued, preview.with_trusted_contact);
  const again = await call<OutreachRun>(`soc/hubs/${hub}/outreach`, { method: "POST", body: "{}" });
  assert.deepEqual([again.created, again.existing, again.telegram_queued], [0, preview.found, 0], "a second press duplicates nothing");

  const open = (await call<{ items: OutreachTask[] }>(`soc/outreach/tasks?state=open&hub_id=${hub}`)).items;
  assert.equal(open.length, preview.found);
  const [first, second] = open;
  const close = (task: OutreachTask, outcome: string) => call<OutreachTask>(`soc/outreach/tasks/${task.id}/close`, { method: "POST", body: JSON.stringify({ outcome }) });
  assert.equal((await close(first, "reached")).outcome, "reached");
  assert.equal((await close(first, "declined")).outcome, "reached", "the first answer stands");
  assert.equal((await close(second, "no_answer")).outcome, "no_answer");
  assert.equal((await close(second, "money_returned")).outcome, "money_returned", "a later call replaces no answer");
  const done = (await call<{ items: OutreachTask[] }>(`soc/outreach/tasks?state=done&hub_id=${hub}`)).items;
  assert.deepEqual(new Set(done.map(task => task.outcome)), new Set(["reached", "money_returned"]));
});

test("hub outreach responses from the backend are validated, naive UTC times included", () => {
  const hub = "00000000-0000-4000-8000-000000000004";
  const row = { client_id: "00000000-0000-4000-8000-000000000001", client: "Айгерім Н.", via: "drop", drop: "Марат Т.", payments: 2, amount_kzt: "45000.00", last_paid_at: "2026-12-09T10:00:00", priority: 51 };
  const preview = { hub_id: hub, found: 1, with_trusted_contact: 0, not_processed: 0, items: [{ ...row, trusted_contact: false }] };
  assert.deepEqual(validateApiResponse(`soc/hubs/${hub}/outreach/preview`, preview), preview);
  const task = { ...row, id: "00000000-0000-4000-8000-0000000000aa", hub_id: hub, state: "done", outcome: "money_returned" };
  assert.deepEqual(validateApiResponse(`soc/outreach/tasks/${task.id}/close`, task, "POST"), task);
  assert.throws(() => validateApiResponse(`soc/outreach/tasks/${task.id}/close`, { ...task, outcome: "maybe" }, "POST"), ApiError);
  assert.throws(() => validateApiResponse(`soc/hubs/${hub}/outreach`, { found: -1 }, "POST"), ApiError);
});
