import { test } from "node:test";
import assert from "node:assert/strict";
import { socUI } from "../www/soc-ui.mjs";

const E = v => String(v ?? "").replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
const view = lang => socUI({
  T: (ru, kk) => (lang === "kk" ? kk : ru), E, amount: String, status: String, label: String,
  caseState: String, lang: () => lang, loading: () => false, days: () => 7, moneyOutcome: String,
});
const proposal = (id, by, extra = {}) => ({
  id, kind: "stoplist_add", subject_id: "00000000-0000-4000-8000-000000000002", state: "pending_approval",
  proposed_by: by, proposed_at: "2026-12-09T08:00:00Z", decided_by: null, decided_at: null,
  decision_note: null, payload: { note: "Транзит <13>" }, ...extra,
});

test("own proposal waits for a second officer, the other one can be decided", () => {
  const html = view("ru").approvals({
    me: "admin_demo",
    pending: [proposal("a1", "officer:admin_demo"), proposal("b2", "officer:officer2_demo")],
    decided: [proposal("c3", "system:stoplist", { state: "approved", decided_by: "officer:officer2_demo", decided_at: "2026-12-09T09:00:00Z" })],
    chain: { ok: true, checked: 42, first_broken_id: null },
  });
  assert.match(html, /Ждут решения · 2/);
  assert.match(html, /class="sx-approval mine"[^]*?Ждёт второго сотрудника/);
  assert.doesNotMatch(html, /data-approve="a1"/, "no approve button on one's own proposal");
  assert.match(html, /data-reject="a1"[^>]*>Отозвать/);
  assert.match(html, /data-approve="b2"/);
  assert.match(html, /data-reject="b2"/);
  assert.match(html, /Система: жалобы клиентов/);
  assert.match(html, /Проверено записей: 42/);
  assert.match(html, /Транзит &#60;13&#62;/, "notes are escaped");
  assert.doesNotMatch(html, /<13>/);
});

test("kazakh text and a broken audit chain", () => {
  const html = view("kk").approvals({ me: "officer2_demo", pending: [], decided: [], chain: { ok: false, checked: 9, first_broken_id: 7 } });
  assert.match(html, /Төрт көз|Екінші қызметкердің шешімдері/);
  assert.match(html, /Бұзылған/);
  assert.match(html, /Алғашқы қате жазба: 7/);
  assert.doesNotMatch(html, /Ждут/);
});

test("graph offers the stop-list form only with a subject", () => {
  const soc = view("ru");
  const data = { nodes: [], edges: [], center: "x" };
  const withForm = soc.graph(data, { subject: "00000000-0000-4000-8000-000000000002" });
  const without = soc.graph(data);
  assert.match(withForm, /id="stop-propose" data-recipient="00000000-0000-4000-8000-000000000002"/);
  assert.doesNotMatch(without, /stop-propose/);
});
