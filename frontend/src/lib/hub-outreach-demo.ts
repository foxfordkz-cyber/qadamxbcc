import type { z } from "zod";
import { DemoError, recipientFlagDemo } from "./demo";
import type { OutreachOutcome, OutreachPreview, OutreachRun, OutreachTask, outreachTasksQuery, outreachTasksSchema } from "./hub-outreach";

/* ---------- Browser demo: the same contract without a backend. ---------- */
const DEMO_PAYERS: Array<[string, "hub" | "drop", number, number, boolean]> = [
  ["Айгерім Н.", "hub", 180000, 0.6, true],
  ["Дмитрий П.", "hub", 95000, 2.5, false],
  ["Гүлнар Ә.", "drop", 140000, 5, true],
  ["Ерлан С.", "hub", 60000, 11, false],
  ["Мадина Қ.", "drop", 45000, 26, false],
  ["Нұрлан Т.", "drop", 20000, 49, false],
];
const DEMO_DROP = "•••• 9001";
const store = globalThis as typeof globalThis & { bccDemoOutreach?: Map<string, OutreachTask> };
const tasks = () => store.bccDemoOutreach ??= new Map();
const demoId = (hub: string, n: number) => `${hub.slice(0, 24)}${(0x0a0000000000 + n).toString(16).padStart(12, "0")}`;
const priority = (total: number, hours: number) => Math.min(60, Math.floor(total / 5000)) + Math.max(0, Math.round(40 * (1 - hours / 72)));

function flaggedHub(hubId: string) {
  if (!recipientFlagDemo(hubId).flagged) throw new DemoError(409, "hub_not_flagged");
}
function demoVictims(hubId: string, now = Date.now()) {
  return DEMO_PAYERS.map(([client, via, total, hours, contact], n) => ({
    client_id: demoId(hubId, n + 1), client, via, drop: via === "drop" ? DEMO_DROP : null, payments: via === "drop" ? 2 : 1,
    amount_kzt: total.toFixed(2), last_paid_at: new Date(now - hours * 3_600_000).toISOString(),
    priority: priority(total, hours), trusted_contact: contact,
  })).sort((a, b) => b.priority - a.priority);
}
export function outreachPreviewDemo(hubId: string): OutreachPreview {
  flaggedHub(hubId);
  const items = demoVictims(hubId);
  return { hub_id: hubId, found: items.length, with_trusted_contact: items.filter(v => v.trusted_contact).length, not_processed: 0, items };
}
export function outreachRunDemo(hubId: string): OutreachRun {
  flaggedHub(hubId);
  let created = 0, existing = 0, queued = 0, none = 0;
  for (const victim of demoVictims(hubId)) {
    const id = demoId(hubId, 0x100 + Number.parseInt(victim.client_id.slice(-4), 16));
    if (tasks().has(id)) { existing++; continue; }
    const { trusted_contact, ...row } = victim;
    tasks().set(id, { ...row, id, hub_id: hubId, state: "open", outcome: null });
    created++;
    if (trusted_contact) queued++; else none++;
  }
  return { found: created + existing, created, existing, telegram_queued: queued, without_trusted_contact: none, not_processed: 0 };
}
export function outreachTasksDemo(query: z.infer<typeof outreachTasksQuery>): z.infer<typeof outreachTasksSchema> {
  const items = [...tasks().values()].filter(task => task.state === query.state && (!query.hub_id || task.hub_id === query.hub_id))
    .sort((a, b) => b.priority - a.priority).slice(0, query.limit);
  return { items: structuredClone(items) };
}
export function outreachCloseDemo(taskId: string, outcome: OutreachOutcome): OutreachTask {
  const task = tasks().get(taskId);
  if (!task) throw new DemoError(404, "task_not_found");
  // As on the server: the first answer stands, but "no answer" can still be replaced.
  if (task.state === "open" || (task.outcome === "no_answer" && outcome !== "no_answer")) Object.assign(task, { state: "done", outcome });
  return structuredClone(task);
}
